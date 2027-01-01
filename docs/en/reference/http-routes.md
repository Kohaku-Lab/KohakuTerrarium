---
title: HTTP routes
summary: Every route of the server, with what it does and what it takes.
tags:
  - reference
  - http
  - api
---

# HTTP routes

Every address the server answers at. How to use them, with the answers, the
chat protocol and the conventions: [HTTP API](http.md).

`scripts/http_routes.py` writes this page from the server's own schema; change the
docstring of a route, not this file. **Takes** names the fields of the query
(after `?`) and of the JSON body; `*` marks a required one. `/docs` of a running
server shows the types.

## Running sessions

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/sessions/active` | Return every active session in the unified shape. |  |
| `GET /api/sessions/active/agents` | Return single-creature sessions in the legacy agent shape. |  |
| `POST /api/sessions/active/agents` |  | `?wait, operation` `{config_path*, llm, pwd, name, name_suggested, on_node, works_at, package_tools_here, watched}` |
| `DELETE /api/sessions/active/agents/{creature_id}` |  | `?wait, operation` |
| `GET /api/sessions/active/agents/{creature_id}` | Return a graph or creature identifier in the legacy agent shape. |  |
| `POST /api/sessions/active/agents/{creature_id}/rename` |  | `{name*}` |
| `POST /api/sessions/active/creature` | Start a single-creature session on the host or a selected worker. | `?wait, operation` `{config_path*, llm, pwd, name, name_suggested, on_node, works_at, package_tools_here, watched}` |
| `POST /api/sessions/active/terrarium` | Start the complete recipe on the explicitly selected runtime node. | `?wait, operation` `{config_path*, llm, pwd, name, name_suggested, on_node, works_at, package_tools_here, watched}` |
| `GET /api/sessions/active/terrariums` | Return multi-creature sessions in the legacy terrarium shape. |  |
| `POST /api/sessions/active/terrariums` |  | `?wait, operation` `{config_path*, llm, pwd, name, name_suggested, on_node, works_at, package_tools_here, watched}` |
| `DELETE /api/sessions/active/terrariums/{session_id}` |  | `?wait, operation` |
| `GET /api/sessions/active/terrariums/{session_id}` | Return a graph or creature identifier in the legacy terrarium shape. |  |
| `POST /api/sessions/active/terrariums/{session_id}/rename` |  | `{name*}` |
| `DELETE /api/sessions/active/{session_id}` | Stop a session. | `?wait, operation` |
| `GET /api/sessions/active/{session_id}` | Return one unified session by graph or creature identifier. |  |
| `GET /api/sessions/active/{session_id}/away` | A session whose machine is away, as it was known last; `404` for another. |  |
| `GET /api/sessions/active/{session_id}/creatures` | The creatures of a session, those of its team on other machines included. |  |
| `POST /api/sessions/active/{session_id}/creatures` |  | `?wait, operation` `{name*, config_path, config_yaml, llm, listen_channels, send_channels, works_at, package_tools_here, watched}` |
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | Remove a creature, with `subtree` also everything spawned below it. | `?subtree, wait, operation` |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/look` | Show a creature with another picture: the id of a look of KT or of the account. | `{look*}` |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/rename` |  | `{name*}` |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | Change how many creatures may live below a creature or in its line. | `{limit, first, ratio}` |
| `POST /api/sessions/active/{session_id}/end` | Explicitly end a conversation and remove its runtime. | `?wait, operation` |
| `POST /api/sessions/active/{session_id}/keep` | Take back that a session stops or ends once its machine is back. |  |
| `POST /api/sessions/active/{session_id}/recipes` |  | `?wait, operation` `{config_path*, watched}` |
| `POST /api/sessions/active/{session_id}/use-all-parts` | Load a session from elsewhere again with all that its file names; it stays so. | `?wait, operation` |
| `GET /api/sessions/open` | Return conversations that are live or not explicitly ended by the user. | `?running, since, told` |
| `POST /api/sessions/open/{conversation_id}/end` | End a live or dormant conversation without implicitly resuming it. | `?wait, operation` |
| `GET /api/sessions/restore-state` |  |  |
| `POST /api/sessions/restore-state/dismiss` |  | `{path*}` |
| `POST /api/sessions/restore-state/retry` | Resume one row again; requests for a row already being retried share it. | `?wait, operation` `{path*}` |

## Channels and wires

| Route | Purpose | Takes |
|---|---|---|
| `POST /api/sessions/topology/{a_session_id}/merge/{b_session_id}` | Make one session of two. | `?channel, creature, direction` |
| `GET /api/sessions/topology/{session_id}/channels` | List a session's shared channels. |  |
| `POST /api/sessions/topology/{session_id}/channels` | Declare a shared channel in a local or worker-hosted session. | `{name*, channel_type, description}` |
| `DELETE /api/sessions/topology/{session_id}/channels/{channel}` | Remove a shared channel, unwiring every member; the graph may split. |  |
| `GET /api/sessions/topology/{session_id}/channels/{channel}` | Return one shared channel or distinguish missing sessions and channels. |  |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | Change a shared channel's description, close or open it, or change when its messages are read; of `attention` only the fields named. | `{description, closed, attention}` |
| `POST /api/sessions/topology/{session_id}/channels/{channel}/rename` | Rename a shared channel of a running session, on every machine that has it. | `{name*}` |
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | Send a message to a channel of the session, wherever it runs. | `{content*, sender, reply_to, message_id}` |
| `POST /api/sessions/topology/{session_id}/connect` | Connect two creatures through a channel, merging graphs when possible. | `{sender*, receiver*, channel, channel_type}` |
| `DELETE /api/sessions/topology/{session_id}/creatures/{creature_id}/wire` | Remove a listen / send edge for a creature on an existing channel. | `{channel*, direction*, enabled}` |
| `POST /api/sessions/topology/{session_id}/creatures/{creature_id}/wire` | Add a creature's listen or send edge on an existing channel. | `{channel*, direction*, enabled}` |
| `POST /api/sessions/topology/{session_id}/disconnect` | Disconnect two creatures and remove any cross-node subscription. | `{sender*, receiver*, channel}` |
| `GET /api/sessions/topology/{session_id}/order` | The order the user gave the lists of a session; who is not named stands behind. |  |
| `PUT /api/sessions/topology/{session_id}/order` | Arrange the creatures or the channels in the lists of a session, for every window. | `{creatures, channels}` |
| `GET /api/sessions/wiring/{session_id}/creatures/{creature_id}/outputs` | List direct output-wiring edges for a creature. |  |
| `POST /api/sessions/wiring/{session_id}/creatures/{creature_id}/outputs` | Add a direct output-wiring edge for a creature. | `{to*, with_content, prompt, prompt_format, allow_self_trigger}` |
| `DELETE /api/sessions/wiring/{session_id}/creatures/{creature_id}/outputs/{edge_id}` | Detach a direct output-wiring edge. |  |
| `GET /api/sessions/wiring/{session_id}/creatures/{creature_id}/sinks` | Check creature existence and return the currently enumerable sinks. |  |
| `DELETE /api/sessions/wiring/{session_id}/creatures/{creature_id}/sinks/{sink_id}` | Detach a previously-wired secondary output sink. |  |

## One running creature

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/sessions/{session_id}/creatures/{creature_id}/asking` | `asks` (null for a creature that cannot), and `whose` choice that is: made `here`, in `settings`, or when it was `start`ed; `settings` is what new creatures do. |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/asking` | Have this creature `ask`, go ahead (`free`), or do as `settings` say. | `{choice*}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/asking/as-before` | Take back the "never ask again" said on `question`, for every creature it was about. | `{question*}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/branches` |  |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/bud` | What to know before a creature becomes two. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/bud` | Let a creature become two: the new one, its bud, has the same conversation, settings and notes, and goes its own way in the same team. | `{name, turn, branch, folder, task, word}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/calls/{job_id}` | One call with all of its arguments and its result, or a piece of its whole output. | `?inside, line, nth, at` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/changes` | List the files that differ from the last commit where the creature works. | `?root` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/chat` | Non-streaming HTTP chat fallback — collects the streaming chunks. | `{message, content}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/command` | Execute a user command against a creature. | `?wait, operation` `{command*, args, language, typed}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/command-inventory` | Return live commands and skills for one creature. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/diff` | Return one changed file's hunks; `path` is relative to the repository. | `?path*, old_path, root, context` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/env` | The environment of the creature's machine; not for limited accounts. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/events/{event_id}` | Lazy single-event fetch: full tool/subagent output on expand. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/give-back` | Have a bud write down what the creature it comes from should know, and leave. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on` | Have a creature go on with a turn that a crash, a silent service or a limit cut off. | `{more}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/history` | Return one bounded history page for a creature or channel tab. | `?since_event_id, paged, stream, limit, before, after, history_id, shared_paths, around` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/history/detail` | Retrieve a full history record identified by an opaque detail token. | `?stream*, ref*, history_id*` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/input` | The `inputs` that wait until the creature's machine is back, oldest first, and the `answers` to its questions. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/input` | Give a creature an input; `waiting` tells the entry when its machine is away. | `{content*, event_id*, branch_view, by, answers}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/input/answers` | Answer questions of a creature; `waiting` has the answers its machine gets once it is back. | `{answers*}` |
| `DELETE /api/sessions/{session_id}/creatures/{creature_id}/input/answers/{event_id}` | Take the answer to a question out of the inputs that wait. |  |
| `DELETE /api/sessions/{session_id}/creatures/{creature_id}/input/{event_id}` | Withdraw an input that waits; `withdrawn` is false when it is on its way. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/interrupt` |  | `{send_now}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/jobs` |  |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/jobs/{job_id}/output` | What a job has written from byte `after` on (without it: its last lines). | `?after` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/keys` | The `keys` of its model's `provider` by `id`, `name` and `state`, the `wanted` one, and `whose` choice that is: made `here`, by the `creature`'s config or by `nobody`. |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/keys` | Use `key_id` before the others; empty follows the order of the settings. | `{key_id}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/mcp` | For whom the caller may add a server to this creature (`for_whom`), its `project`, and its name in `studio` when its config can be opened there. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/mcp` | Give servers to whom they are for; the answer lists all this creature has then. | `{servers*, whose}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/mcp/read` | The servers a pasted text describes, and what it leaves open; nothing is saved. | `{text*}` |
| `DELETE /api/sessions/{session_id}/creatures/{creature_id}/mcp/{name}` | Take a server away from whom it is for. | `?whose` |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/mcp/{name}` | Have a server be for others than before. | `{whose*, to*}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/memory` | The notes; while its machine is away, those this server has of it. |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/memory` |  | `{name*, text, base, where}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/memory/earlier` | What a note said before it was changed or deleted, the newest text first. | `?name*, where` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/memory/take-over` | Go on with the kept notes of a project whose folder was renamed or moved. | `{folder*}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/messages/{msg_idx}/edit` |  | `{content*, turn_index, user_position, branch_view, request_id, target, on_busy}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/messages/{msg_idx}/rewind` |  |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/model` |  | `{model*}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/modules` |  |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options` |  |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options` |  | `{values}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/toggle` | Turn a module on or off: to `enabled`, or to the other state without it. | `{enabled}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/native-tool-options` |  |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/native-tool-options` |  | `{tool*, values}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/outage` | End the wait of a creature for the service of its model. | `{stop}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/pearls` | The creature's pearls with their versions, on the given or selected branch. | `?branch_view` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/pearls` | Keep text or a picture as a pearl; returns the pearls and its `pearl_id`. | `{kind*, title, content, artifact}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/pearls/saved-as` | The `session` and `creature` its pearls have in `/api/pearls`. |  |
| `DELETE /api/sessions/{session_id}/creatures/{creature_id}/pearls/{pearl_id}` | Delete a pearl with every version; returns the pearls left. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/pearls/{pearl_id}/versions` | Append the user's own version; `409` when a newer one exists than theirs. | `{based_on*, content, title}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/pearls/{pearl_id}/versions/{version_id}` | One version; a page comes with its source, data and saved state. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/pearls/{pearl_id}/versions/{version_id}/content` | The version's content file. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/pearls/{pearl_id}/versions/{version_id}/errors` | Tell the creature with its next request what failed in the page the user has open. | `{errors*}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/pearls/{pearl_id}/versions/{version_id}/restore` | Append an earlier version as the newest one; returns the updated pearls. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/pictures` | Whether the creature `has` the picture tool, which `model` draws and `whose` choice that is: made `here`, by the `creature`'s config, in `settings`, or by `nobody`; `last_pictures` go along with a request, -1 when the creature decides. |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/pictures` | Set what is given; null for `model` or `last_pictures` follows the settings. | `{model, last_pictures}` |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/place` | Let the tools of a creature work at another place; it is reached first, and when that fails nothing changes. | `{works_at, folder, package_tools_here}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/place/again` | Try the line to the place of a creature again now. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/plugins` |  |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/plugins/{plugin_name}/toggle` |  | `{enabled}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/promote/{job_id}` |  |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/regenerate` |  | `{turn_index, branch_view, request_id, target, on_busy}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/scratchpad` | Its entries by name; while it cannot answer, the notes its session file has. |  |
| `PATCH /api/sessions/{session_id}/creatures/{creature_id}/scratchpad` |  | `{updates*}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/shell-lines` | Start a line; the `machine` and the `folder` it runs in. | `{id*, line*}` |
| `DELETE /api/sessions/{session_id}/creatures/{creature_id}/shell-lines/{line_id}` | End the line and what it started. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/shell-lines/{line_id}` | What the line wrote from character `after` on; waits some seconds for news. | `?after` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/start` | Start a creature; on a machine that is away only take back a stop that waits. |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/stop` | Stop a creature; `waiting` names it when its machine is away: it stops then. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/subagents/conversation` | Return a live or persisted sub-agent conversation. | `?job_id, name, run` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/subagents/{name}/send` | Send a user message to a running sub-agent. | `{content, message, job_id}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/system-prompt` |  |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/tasks/{job_id}/stop` |  |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/triggers` |  |  |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/triggers` | Give a running creature a timed check of the user's own. | `{prompt*, every_minutes, hourly_at, daily_at, what, which, between, days}` |
| `DELETE /api/sessions/{session_id}/creatures/{creature_id}/triggers/{trigger_id}` | Take one of its times from a creature, also one it or its config set. |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/triggers/{trigger_id}` | Give one of its times another time or text; it keeps its name. | `{prompt*, every_minutes, hourly_at, daily_at, what, which, between, days}` |
| `POST /api/sessions/{session_id}/creatures/{creature_id}/undo` | Put back the lines a creature changed, where its own lines still stand. | `{changes*, again, texts}` |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/undone` | The places of the creature's changes that are taken back now. |  |
| `GET /api/sessions/{session_id}/creatures/{creature_id}/working-dir` |  |  |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/working-dir` |  | `{path*, with_unused}` |
| `GET /api/sessions/{session_id}/input` | As the list of one creature, for every creature of a session. |  |
| `GET /api/sessions/{session_id}/pearls` | The pearls of every creature of the session, by creature id. |  |

## Drives

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/sessions/{session_id}/drives` | Return filtered, redacted Drive rows for a session graph. | `?status, kind, owner, assignee, mine, include_terminal` |
| `POST /api/sessions/{session_id}/drives` | Create a Drive in the session's graph, owned by the caller by default. | `{kind*, title*, scope_type, scope_id, owner, owner_scope, spec, presentation, metadata, assignee_creature_id, priority, not_before, expires_at, dependency_ids, policy_name, policy_options, schema_version, idempotency_key}` |
| `POST /api/sessions/{session_id}/drives/deliveries/{delivery_id}/replay` | Replay a dead-letter delivery by minting a new delivery record. |  |
| `GET /api/sessions/{session_id}/drives/{drive_id}` | Return full Drive detail or an ACL-redacted row. |  |
| `PATCH /api/sessions/{session_id}/drives/{drive_id}` | Apply a revision-checked patch without changing Drive identity. | `{expected_revision*, idempotency_key, title, spec, presentation, metadata, priority, status_reason, not_before, expires_at, dependency_ids, policy_options}` |
| `POST /api/sessions/{session_id}/drives/{drive_id}/approve` | Approve a pending terminal proposal with verifier or operator authority. | `{proposal_id*}` |
| `POST /api/sessions/{session_id}/drives/{drive_id}/assign` | Assign or reassign a Drive to a graph member. | `{assignee_creature_id*, assignee_graph_id, expected_revision*, idempotency_key}` |
| `GET /api/sessions/{session_id}/drives/{drive_id}/audit` | Return the ACL-gated canonical mutation history. |  |
| `GET /api/sessions/{session_id}/drives/{drive_id}/deliveries` | Return ACL-gated retry, recovery, and dead-letter history. |  |
| `POST /api/sessions/{session_id}/drives/{drive_id}/finish` | End a Drive as done, also one that waits for this approval. |  |
| `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` | Give a Drive that stopped its next turn, with `more` of a used-up budget. | `{more}` |
| `POST /api/sessions/{session_id}/drives/{drive_id}/owner` | Transfer Drive ownership through an explicit audited mutation. | `{new_owner*, expected_revision*, idempotency_key}` |
| `GET /api/sessions/{session_id}/drives/{drive_id}/progress` | Return ACL-gated, append-only progress observations. |  |
| `POST /api/sessions/{session_id}/drives/{drive_id}/progress` | Append a progress observation without requiring a revision. | `{summary*, evidence, idempotency_key}` |
| `POST /api/sessions/{session_id}/drives/{drive_id}/propose` | Propose a terminal transition (complete/fail). | `{target_status*, evidence, reason, expected_revision}` |
| `POST /api/sessions/{session_id}/drives/{drive_id}/transition` | Apply a generic pause, resume, wait, block, or cancel transition. | `{target_status*, expected_revision*, status_reason, idempotency_key}` |
| `POST /api/sessions/{session_id}/drives/{drive_id}/unassign` | Remove a Drive's assignee with graph authority. | `{expected_revision*, idempotency_key}` |
| `POST /api/sessions/{session_id}/drives/{drive_id}/wake` | Re-arm pursuit for a Drive within the session graph. | `{expected_revision, idempotency_key}` |

## Guests of a session

| Route | Purpose | Takes |
|---|---|---|
| `POST /api/link/call` |  |  |
| `POST /api/link/join` |  |  |
| `GET /api/link/kt-link.py` | The `kt-link` program, for a machine that has no KT. |  |
| `GET /api/sessions/{session_id}/guests` | The agents that hold a key of this session, here or away, and open codes. |  |
| `POST /api/sessions/{session_id}/guests/invitations` | Create a one-time code, shown only in this answer; `text` is for the agent. | `{privileged, at, chosen}` |
| `DELETE /api/sessions/{session_id}/guests/{guest_id}` | Take back an invitation or a key; a guest that is here leaves at once. |  |

## Saved sessions

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/sessions` | List indexed sessions with search, sorting, facets, and pagination. | `?limit, offset, search, refresh, full_rescan, sort, order, status, config_type, node_id, project, after, before, creature, gems, read, hidden, studio, pinned_first` |
| `GET /api/sessions/bud-copies` | The copies of Git projects that buds work in, on this computer. |  |
| `POST /api/sessions/bud-copies/delete` | Delete those of the copies `ids` in which nothing is lost, with their branches. | `{ids*}` |
| `GET /api/sessions/choices` | What the list can be narrowed to: `oldest`, a time, and `creatures` by name. |  |
| `GET /api/sessions/converting` | List the saved sessions that are being converted to the present format. |  |
| `POST /api/sessions/delete` | Delete these sessions one after the other, as `DELETE /{session_name}` does. | `?wait, operation` `{names*, artifacts, for_good}` |
| `GET /api/sessions/deleted` | The deleted conversations that can still come back, the last one first. | `?limit, offset` |
| `PUT /api/sessions/deleted/days` | Set the days, also for what is deleted already; answers with the list. | `{days*}` |
| `POST /api/sessions/deleted/delete` | Delete them for good; answers with the list that is left, and `failed`. | `{ids}` |
| `POST /api/sessions/deleted/restore` | Bring deleted conversations back to where they were. | `{ids}` |
| `POST /api/sessions/deletion` | What deleting these sessions concerns, each with its parts on all machines. | `{names*}` |
| `GET /api/sessions/disk-usage` | What the caller's saved sessions take on the disk: files in use, old files, search, media. |  |
| `POST /api/sessions/import` | Save the session in the body: a session file, or the archive of one with pictures. | `?name` |
| `GET /api/sessions/left-files` | The files that sessions left behind and no saved session shows any more. |  |
| `POST /api/sessions/left-files/delete` | Delete the left files of these `ids`; returns the list, and `kept` ids. | `{ids*}` |
| `GET /api/sessions/marks` | The names of the sessions the user `pinned`, and of those put away (`hidden`). |  |
| `PUT /api/sessions/marks` | Pin or put away the sessions `names`, or undo it; answers with all marks. | `{names*, pinned, hidden}` |
| `GET /api/sessions/old-files` | The files of an older format whose sessions go on in a newer file beside them. |  |
| `POST /api/sessions/old-files/delete` | Delete the old files of these `ids`; returns the list, and what is `kept`. | `{ids*}` |
| `GET /api/sessions/reading` | How far the first look at the session files after a start is. |  |
| `GET /api/sessions/rooms` | Per running session and channel: its `last` message, how many are `new` to the user from `first_new` on, how many of those speak `to_you`, and how many `decisions` it has. |  |
| `GET /api/sessions/rooms/{session_id}/{channel}/decisions` | The messages of a channel that settled something, newest first. |  |
| `DELETE /api/sessions/rooms/{session_id}/{channel}/decisions/{message_id}` | Take the mark of a decision from a message. |  |
| `PUT /api/sessions/rooms/{session_id}/{channel}/decisions/{message_id}` | Mark a message as one that settles something. |  |
| `GET /api/sessions/rooms/{session_id}/{channel}/find` | The newest messages of a channel with every word of `q` in them or their sender. | `?q*, limit` |
| `POST /api/sessions/rooms/{session_id}/{channel}/read` | The user has read a channel; `changed` when that was not known yet. | `{message_id}` |
| `POST /api/sessions/rooms/{session_id}/{channel}/read-now` | Have creatures read now what waits for them in a channel; `readers` are the names of those who had something to read. | `{creatures}` |
| `POST /api/sessions/rooms/{session_id}/{channel}/stop` | Stop all members of a channel at once; `stopped` when somebody was at work. |  |
| `GET /api/sessions/stats` | Return aggregations over the sessions of the caller's list. |  |
| `POST /api/sessions/{session_id}/go-on` | Have every creature of a session go on that one restart of KT cut off. | `{id*}` |
| `GET /api/sessions/{session_id}/left-running` | What still runs after the command that started it has ended, the oldest first. |  |
| `POST /api/sessions/{session_id}/left-running/{left_id}/end` | End what a command left running on the machine `node`. | `?node` |
| `POST /api/sessions/{session_id}/task` | Have the creature a user would talk to work on a task. | `{text*, timeout, background_wait, commands, language}` |
| `DELETE /api/sessions/{session_name}` | Delete every file belonging to one logical saved session. | `?artifacts, team, for_good, wait, operation` |
| `GET /api/sessions/{session_name}/artifact-path/{filepath}` | Report the absolute local path of a session artifact. |  |
| `GET /api/sessions/{session_name}/artifacts/{filepath}` | Serve a session artifact while enforcing directory containment. | `?small` |
| `GET /api/sessions/{session_name}/calls/{job_id}` | One call with all of its arguments and its result, or a piece of its whole output. | `?agent*, inside, line, nth, at` |
| `GET /api/sessions/{session_name}/deletion` | What deleting a session concerns: its other files, its pearls, its machine. | `?team` |
| `GET /api/sessions/{session_name}/diff` | Return a structured diff of one conversation against another session. | `?other*, agent` |
| `GET /api/sessions/{session_name}/events` |  | `?agent, turn_index, types, from_ts, to_ts, limit, cursor` |
| `GET /api/sessions/{session_name}/exchanges` | The last `limit` quoted exchanges of the primary (or given) agent. | `?agent, limit` |
| `GET /api/sessions/{session_name}/export` | Stream a session transcript in `md`, `html`, or `jsonl`. | `?format, agent` |
| `GET /api/sessions/{session_name}/file` | The session as one file, also while it runs; a damaged one as it is. | `?whole` |
| `POST /api/sessions/{session_name}/fork` | Fork a session at `at_event_id`, or after `at_turn`, into a new store. | `{at_event_id, at_turn, agent, branch, mutate, name}` |
| `GET /api/sessions/{session_name}/give` | What a copy of the session would bring from `outside` its working folders. |  |
| `POST /api/sessions/{session_name}/give` | Copy the session as it is now into the history of the person `to`, and tell them. | `{to*}` |
| `GET /api/sessions/{session_name}/history` | Return session metadata and available read-only history targets. |  |
| `GET /api/sessions/{session_name}/history/{target}` | Return one bounded history page for an agent, root, or channel target. | `?paged, stream, limit, before, after, history_id, shared_paths, around` |
| `GET /api/sessions/{session_name}/history/{target}/detail` | Retrieve the full value for a saved or live-store history preview. | `?stream*, ref*, history_id*` |
| `PUT /api/sessions/{session_name}/project` |  | `{project_id*}` |
| `GET /api/sessions/{session_name}/questions/since` | By the id of an open proposal `{"in": branch}` or `{"gone": name}`. |  |
| `POST /api/sessions/{session_name}/questions/{question}/answer` | Answer an open question from where its session is not shown; one that sleeps is resumed for it. | `{action*, values, ts*}` |
| `POST /api/sessions/{session_name}/questions/{question}/decline` | End an open question with "no, or not now"; a session that sleeps is not started. |  |
| `POST /api/sessions/{session_name}/resume` | Resume a session once, for all who ask for it. | `?wait, operation` `{on_node, members, pwd, workspace_overrides, member_workspace_overrides, member_pwd_overrides, image_repair_confirmation, member_image_repair_confirmations}` |
| `POST /api/sessions/{session_name}/resume/preflight` | Inspect local session workspaces without creating a runtime. | `{on_node, members, pwd, workspace_overrides, member_workspace_overrides, member_pwd_overrides}` |
| `GET /api/sessions/{session_name}/search` | Search a session's history by keywords or meaning. | `?q*, mode, k, agent, type, tool, wait` |
| `POST /api/sessions/{session_name}/search/build` | Validate a build request and return its progress WebSocket path. | `{embedder, model, dimensions, force}` |
| `POST /api/sessions/{session_name}/search/prepare` | Bring a session's search index on, for somebody about to search. | `?wait` |
| `GET /api/sessions/{session_name}/search/status` | Return the current vector-index state of a session, of its whole team. |  |
| `GET /api/sessions/{session_name}/subagents` | List persisted sub-agent runs in one session or cluster. | `?parent, name, job_id` |
| `GET /api/sessions/{session_name}/subagents/conversation` | Read an exact persisted conversation with safe legacy fallback. | `?parent*, job_id, name, run` |
| `GET /api/sessions/{session_name}/summary` | Totals and hot turns; `only=subagents` gives just what those used and, in `left`, each creature that left. | `?agent, only` |
| `POST /api/sessions/{session_name}/summary/refresh` |  |  |
| `PUT /api/sessions/{session_name}/summary/text` |  | `{text}` |
| `GET /api/sessions/{session_name}/timeline` | Compact per-event timing spans for the trace-tab lane overview. | `?agent, limit, after` |
| `PUT /api/sessions/{session_name}/title` | Name a session; a running one is renamed live, empty text clears the name. | `{title}` |
| `GET /api/sessions/{session_name}/tree` | The session with its forks, attached agents and what was merged into it. |  |
| `GET /api/sessions/{session_name}/turns` |  | `?agent, from_turn, to_turn, limit, offset, aggregate` |

## Copies from other accounts

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/given` | The copies the caller was given, the last first, each with `by` and `seen`. |  |
| `GET /api/given/people` | The user names of those the caller can give something to. |  |
| `POST /api/given/seen` | The caller has seen that it was given these. | `{ids*}` |

## Projects

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/projects` | Every project with session counts, plus the unassigned tally. | `?include_hidden` |
| `POST /api/projects` | Save a folder as a project; an already saved folder is returned. | `{path*, node, name}` |
| `PUT /api/projects/order` | Replace the displayed order of one node and pin group. | `{order*, node, pinned, include_hidden}` |
| `DELETE /api/projects/{project_id}` | Forget a saved project; its sessions stay and it may reappear as found. |  |
| `PATCH /api/projects/{project_id}` | Rename, pin, or hide a project; `name: null` restores the default. | `{name, pinned, hidden}` |
| `GET /api/projects/{project_id}/mcp` | The servers of a project and those for every creature: `name`, `about` (the program, or the host of the address), `source` and `enabled`; nothing else of them. |  |
| `POST /api/projects/{project_id}/mcp` | Give every session of a project servers, which saves the project. | `{servers*}` |
| `POST /api/projects/{project_id}/mcp/read` | The servers a pasted text describes, and what it leaves open; nothing is saved. | `{text*}` |
| `DELETE /api/projects/{project_id}/mcp/{name}` | Take a server away from every session of a project. |  |
| `PUT /api/projects/{project_id}/mcp/{name}` | Turn a server on or off for a project: one of its own, or one for every creature. | `{enabled*}` |
| `GET /api/projects/{project_id}/session-order` | Return or initialize the stored order for a project's saved sessions. |  |
| `PUT /api/projects/{project_id}/session-order` | Replace the stored order for a project's saved sessions. | `{order*}` |

## Gems

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/gems` |  |  |
| `POST /api/gems` |  | `{name, creature, model, look, purpose, looks_after, settings, page_zone}` |
| `GET /api/gems/book` | The pages, that of who the user is first; `by` is null for what the user wrote. |  |
| `POST /api/gems/book/lines` |  | `{text*, page, title, due}` |
| `DELETE /api/gems/book/lines/{line_id}` |  |  |
| `PATCH /api/gems/book/lines/{line_id}` |  | `{text, page, due, was}` |
| `POST /api/gems/book/lines/{line_id}/restore` | Put a line back that was taken out. |  |
| `PATCH /api/gems/book/pages/{page_id}` |  | `{title*}` |
| `GET /api/gems/options` |  |  |
| `GET /api/gems/options/memory-model` | The model that remembers earlier things beside `model`, and `why`: `chosen` by the user, a `small` one of the same service, or its `own`. | `?model, gem` |
| `GET /api/gems/options/month` | By rhythm, about what a month uses: tokens, and money where it is paid by use. | `?model, gem` |
| `DELETE /api/gems/{gem_id}` |  |  |
| `GET /api/gems/{gem_id}` |  |  |
| `PATCH /api/gems/{gem_id}` |  | `{name, creature, model, look, purpose, looks_after, settings}` |
| `GET /api/gems/{gem_id}/chat` |  |  |
| `POST /api/gems/{gem_id}/chat/links` |  | `{app*, token*, language}` |
| `DELETE /api/gems/{gem_id}/chat/links/{link_id}` |  |  |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` |  |  |
| `DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` |  |  |
| `PATCH /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` |  | `{kind, everybody, people, collect_seconds, shows_typing}` |
| `GET /api/gems/{gem_id}/chat/symbols` | The emoji and stickers of its chat apps: `token` in a text, `key`. |  |
| `GET /api/gems/{gem_id}/chat/symbols/picture` |  | `?key*` |
| `GET /api/gems/{gem_id}/diary` |  | `?limit, before` |
| `POST /api/gems/{gem_id}/open` | The session to talk to it in, loaded if needed. |  |
| `POST /api/gems/{gem_id}/questions/{question}` | The answer of the user to one version of a question it put. | `{action*, values}` |
| `POST /api/gems/{gem_id}/rest` |  | `{until, end}` |
| `GET /api/gems/{gem_id}/results` |  | `?limit` |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` |  |  |
| `GET /api/gems/{gem_id}/used` | Tokens and money of the last `days`, with the sessions it started. |  |
| `POST /api/gems/{gem_id}/wake` |  |  |
| `GET /api/gems/{gem_id}/work` |  |  |
| `POST /api/gems/{gem_id}/work` |  | `{what, state, note, wake}` |
| `DELETE /api/gems/{gem_id}/work/{item_id}` |  |  |
| `PATCH /api/gems/{gem_id}/work/{item_id}` |  | `{what, state, note, wake}` |
| `GET /api/looks` | The looks, and the limits for the files of a new one. |  |
| `POST /api/looks` | Make a look of a draft. | `{draft*, name*}` |
| `POST /api/looks/drafts` | Begin a look; the body is a zip file with its pictures, or empty. |  |
| `DELETE /api/looks/drafts/{draft}/{part}` |  |  |
| `PUT /api/looks/drafts/{draft}/{part}` | Take the body as one picture of a draft; `name` is that of its file. | `?name` |
| `DELETE /api/looks/{look}` | Remove a look; `gems` names the new one of each Gems that had it. |  |
| `GET /api/looks/{look}/{picture}.webp` | One picture of a look or a draft: `still`, `face` or the sheet of a loop. |  |

## Stickers

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/stickers` | The packs and their stickers, and what KT's own pack needs. |  |
| `POST /api/stickers/download` | Get KT's own pack; answers with the new list. |  |
| `POST /api/stickers/match` | The key of the sticker for each mark of a Gems with the figure `look`. | `{look, words*}` |
| `GET /api/stickers/{pack}/{sticker}` |  |  |

## Voice

| Route | Purpose | Takes |
|---|---|---|
| `POST /api/voice/hear` | Write a recording down: `text`, and the `model` that heard it. |  |
| `POST /api/voice/say` | A text as a sound file, in the voice of a package. | `{text*, voice*, language}` |
| `GET /api/voice/voices` | The voices that packages bring, beside those of the browser. |  |

## Symbionts

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/symbionts` |  |  |
| `POST /api/symbionts/invitations` | Create a one-time code, shown only in this answer; `text` is for the agent. | `{at, chosen}` |
| `DELETE /api/symbionts/{symbiont_id}` | Take back an invitation or a key; its timeline is kept. |  |
| `POST /api/symbionts/{symbiont_id}/files` | Save the request body, the bytes of one file, for the next message. | `?name*` |
| `GET /api/symbionts/{symbiont_id}/files/{path}` | The copy of a file it showed with a question, or was given. |  |
| `POST /api/symbionts/{symbiont_id}/messages` | Words of the user; they wake it if it waits, else it reads them later. | `{text, files}` |
| `POST /api/symbionts/{symbiont_id}/questions/{question}` | The answer of the user to one version of a question it put. | `{action*, values}` |
| `POST /api/symbionts/{symbiont_id}/read` |  | `{seq*}` |
| `DELETE /api/symbionts/{symbiont_id}/record` | Delete the timeline and the list of one that has left. |  |
| `GET /api/symbionts/{symbiont_id}/timeline` |  | `?limit, before` |
| `GET /api/symbionts/{symbiont_id}/work` |  |  |

## Files

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/files/browse` | Return browsable directories, on this server with the caller's own folder first. | `?path, node, place` |
| `POST /api/files/delete` | Delete a file, or a directory with all it holds. | `?node, place` `{path*}` |
| `GET /api/files/find` | Find files below a folder by a part of their name, the best match first. | `?root*, query, node, place` |
| `POST /api/files/mkdir` | Create a directory, including parent directories. | `?node, place` `{path*}` |
| `POST /api/files/page-folder` | A key with which the page of a file reads what lies beside it. | `?node, place` `{folder*, session, creature}` |
| `GET /api/files/page-folder/{key}` | The names that a page asked for with `key` and that could not be read; `known` is false for a key that this server does not have any more. |  |
| `POST /api/files/page-folder/{key}` | Let the page with `key` also read `paths`, files elsewhere that it names: their `names` below the key, in the same order. | `{paths, views}` |
| `GET /api/files/raw` | Serve a file's bytes with its media type; how `file://` media loads. | `?path*, session, creature, download, within, conversation, speaker, node, place` |
| `GET /api/files/read` | Read a file and return its content with metadata. | `?path*, session, creature, node, place` |
| `POST /api/files/rename` | Rename or move a file/directory. | `?node, place` `{old_path*, new_path*}` |
| `GET /api/files/space` | Return the free bytes of the disk that `path` is on or would be on. | `?path*, node, place` |
| `GET /api/files/tree` | Return a bounded file tree for lazy branch expansion. | `?root*, depth, node, place` |
| `POST /api/files/upload` | Save the request body, the bytes of one file, as `path`. | `?path*, replace, session, creature, folder, node, place` |
| `POST /api/files/write` | Write content to a file, creating parent directories if needed. | `?node, place` `{path*, content*}` |

## Long work

| Route | Purpose | Takes |
|---|---|---|
| `DELETE /api/jobs/{job_id}` | Stop a running job and return its last state. |  |
| `GET /api/jobs/{job_id}` | The state of a job: `running`, `done`, `failed` or `cancelled`. | `?seen, wait` |

## Catalog and Studio

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/catalog/builtins/embedding_presets` | List embedding presets grouped by provider family. |  |
| `GET /api/catalog/builtins/inputs` |  |  |
| `GET /api/catalog/builtins/models` | List configured LLM profiles. |  |
| `GET /api/catalog/builtins/outputs` |  |  |
| `GET /api/catalog/builtins/plugin_hooks` |  |  |
| `GET /api/catalog/builtins/plugins` | Builtin + workspace + installed-package plugins, each with its hooks. |  |
| `GET /api/catalog/builtins/sizes` | Tokens that each tool, sub-agent and trigger adds to every request, by name. |  |
| `GET /api/catalog/builtins/subagents` |  |  |
| `GET /api/catalog/builtins/subagents/{name}/doc` |  |  |
| `GET /api/catalog/builtins/tools` | Builtin + workspace + installed-package tools. |  |
| `GET /api/catalog/builtins/tools/{name}/doc` |  |  |
| `GET /api/catalog/builtins/triggers` | Universal setup-tool triggers + workspace + package triggers. |  |
| `GET /api/catalog/commands` | List builtin slash commands with aliases and access layers. |  |
| `GET /api/catalog/creatures` |  |  |
| `POST /api/catalog/creatures` |  | `{name*, base_config, description, starter, purpose, model, fork_from}` |
| `GET /api/catalog/creatures-scan` | Discover configurations for the selected execution node. | `?on_node` |
| `GET /api/catalog/creatures-scan/before-start` | The description of a creature or recipe, and when it would first wake by itself. | `?path*` |
| `DELETE /api/catalog/creatures/{name}` | Delete a creature with all that is in its folder; its conversations go on. | `?for_good` |
| `GET /api/catalog/creatures/{name}` |  |  |
| `PUT /api/catalog/creatures/{name}` |  | `{config, prompts, removed, seen}` |
| `POST /api/catalog/creatures/{name}/copy` | Copy a creature of the open workspace into the caller's own project. |  |
| `GET /api/catalog/creatures/{name}/prompts/{rel}` |  |  |
| `PUT /api/catalog/creatures/{name}/prompts/{rel}` |  | `{content*}` |
| `GET /api/catalog/deleted` | What can still come back, the last one first: `{items, bytes, days}`. |  |
| `POST /api/catalog/deleted/delete` | Delete them for good; the list that is left, and `failed`. | `{ids}` |
| `POST /api/catalog/deleted/restore` | Bring them back to where they were. | `{ids}` |
| `POST /api/catalog/manifest/sync` |  | `{kind*, name*}` |
| `POST /api/catalog/marketplace/install` | Resolve and install a package spec, blocking until completion. | `{spec*, name, editable, on_node}` |
| `POST /api/catalog/marketplace/install-file` | Install the package in a zip file, which is the body of the request, on this machine or `on_node`. | `?filename*, on_node` |
| `GET /api/catalog/marketplace/packages` | List packages using first-source-wins deduplication; `recommended` names those KT recommends on this machine. |  |
| `GET /api/catalog/marketplace/packages/{name}` | Detail view for a single package (resolves to newest non-yanked version). |  |
| `POST /api/catalog/marketplace/refresh` | Refetch every source and replace the on-disk cache. |  |
| `GET /api/catalog/marketplace/search` | Substring + tag + author filter. | `?q, tag, author` |
| `DELETE /api/catalog/marketplace/sources` | Remove a source by URL or alias supplied as a query parameter. | `?target*` |
| `GET /api/catalog/marketplace/sources` | Configured source list (in lookup order). |  |
| `POST /api/catalog/marketplace/sources` |  | `{url*, alias}` |
| `GET /api/catalog/models` | Load profile availability without blocking the event loop on config reads. |  |
| `POST /api/catalog/modules/tools/{name}/try` | Call the saved tool once; `{ok, output, error, line, seconds}`. | `{args, pwd}` |
| `GET /api/catalog/modules/{kind}` |  |  |
| `POST /api/catalog/modules/{kind}` |  | `{name*, template, description, plug_into}` |
| `DELETE /api/catalog/modules/{kind}/{name}` | Delete a part with the files beside it; `users` are who names it. | `?for_good` |
| `GET /api/catalog/modules/{kind}/{name}` |  |  |
| `PUT /api/catalog/modules/{kind}/{name}` |  | `{mode, form, execute_body, raw_source}` |
| `POST /api/catalog/modules/{kind}/{name}/check` | Compile and load the saved module as a creature would; `{ok, errors, loaded}`. |  |
| `POST /api/catalog/modules/{kind}/{name}/copy` | Copy a module of the open workspace into the caller's own project. |  |
| `GET /api/catalog/modules/{kind}/{name}/doc` |  |  |
| `PUT /api/catalog/modules/{kind}/{name}/doc` |  | `{content}` |
| `POST /api/catalog/modules/{kind}/{name}/plug` | Wire the module into the named workspace creatures. | `{creatures*}` |
| `POST /api/catalog/modules/{kind}/{name}/unplug` | Remove the module from the named workspace creatures. | `{creatures*}` |
| `POST /api/catalog/modules/{kind}/{name}/view` | Unsaved edits as source and as form: what a save would write, not written. | `{mode, form, execute_body, raw_source}` |
| `GET /api/catalog/modules/{kind}/{name}/wiring` | How a creature config loads this module, and which creatures do. |  |
| `GET /api/catalog/packages` | List installed catalog entries without blocking the event loop. |  |
| `POST /api/catalog/packages/bring` | Install a package of this computer on `on_node`, as it is here. | `{name*, on_node*}` |
| `POST /api/catalog/packages/install` | Install a package; `notes` are what there is to tell about it. | `{url*, name}` |
| `GET /api/catalog/packages/newer` | The packages that an update of all brings forward, as far as KT knows; a git repository has no `version`. |  |
| `POST /api/catalog/packages/uninstall` | Uninstall a package by name, from this machine or `on_node`; `notes` say where changed files of it are kept. | `{name*, on_node}` |
| `POST /api/catalog/packages/update-all` | Update every git-backed installed package; returns a summary. |  |
| `POST /api/catalog/packages/{name}/copy` | Copy a creature or module of a package into the caller's own project. | `{kind*, name*}` |
| `GET /api/catalog/packages/{name}/files` |  |  |
| `GET /api/catalog/packages/{name}/files/{path}` |  |  |
| `PUT /api/catalog/packages/{name}/files/{path}` |  | `{content*, sha256_expected}` |
| `GET /api/catalog/packages/{name}/parts` | The creatures and modules of a package, and what a change of them means. |  |
| `POST /api/catalog/packages/{name}/update` | Update a package of this machine or `on_node` and surface updater failures. | `?on_node` |
| `POST /api/catalog/schema` |  | `{kind*, name, type, module, class_name}` |
| `GET /api/catalog/server-info` | Return server environment info (cwd, platform, etc.). | `?on_node` |
| `GET /api/catalog/server-info/diagnostics` | Return a paste-ready snapshot of runtime, paths, and daemon state. |  |
| `GET /api/catalog/skills` | List skills discoverable from the workspace context with persisted state. |  |
| `POST /api/catalog/skills/{name}/toggle` | Flip and persist the enabled state of a discoverable skill. |  |
| `DELETE /api/catalog/teams/{name}` | Delete a team, by the name of its folder. | `?for_good` |
| `GET /api/catalog/templates` |  |  |
| `POST /api/catalog/templates/render` |  | `{id*, context}` |
| `GET /api/catalog/terrariums-scan` | Scan configured roots without blocking the event loop on filesystem I/O. |  |
| `POST /api/catalog/validate/creature` | Run pydantic + reference validation over a creature config. | `{config}` |
| `POST /api/catalog/validate/module` | Validate a catalog module's kind and Python syntax. | `{kind*, source*}` |
| `GET /api/catalog/workspace` |  |  |
| `POST /api/catalog/workspace/close` |  |  |
| `POST /api/catalog/workspace/open` |  | `{path*, unless_open}` |
| `POST /api/catalog/workspace/package` | Make a package of parts of the open workspace, and link it as an installed one. | `{name*, folder*, parts}` |
| `GET /api/catalog/workspace/project` |  |  |
| `GET /api/registry/extensions` |  |  |
| `GET /api/registry/extensions/{kind}/{name}` | Return the first extension matching `(kind, name)`. |  |

## Studio: packages and starters

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/studio/meta/health` | Liveness probe. |  |
| `GET /api/studio/meta/version` | Component versions, whether workers may connect, and how many machines there are. |  |
| `GET /api/studio/packages` | Return a summary of every kt package installed on this or another machine, with whether it `updates`, what is `newer` and the Python libraries it `lacks`. | `?on_node, with_missing` |
| `POST /api/studio/packages/look` | Ask the marketplaces and repositories of the packages installed here, or on another machine, what is newer; `news` tells whether the list has to be read again. | `?on_node` |
| `GET /api/studio/packages/{name}` | Return package metadata and extension counts for one Studio card. |  |
| `GET /api/studio/packages/{name}/creatures` | List config-backed creatures exported by an installed package. |  |
| `GET /api/studio/packages/{name}/io` | Input / output modules declared in the package's `kohaku.yaml`. |  |
| `GET /api/studio/packages/{name}/modules/{kind}` | List file-backed modules of a requested package kind. |  |
| `GET /api/studio/packages/{name}/plugins` | Plugins declared in the package's `kohaku.yaml`. |  |
| `GET /api/studio/packages/{name}/skills` | Skills declared in the package's optional `kohaku.yaml` slot. |  |
| `GET /api/studio/packages/{name}/tools` | Tools declared in the package's `kohaku.yaml`. |  |
| `GET /api/studio/packages/{name}/triggers` | Triggers declared in the package's `kohaku.yaml`. |  |
| `GET /api/studio/starters` |  | `?kind` |
| `POST /api/studio/starters/preview` |  | `{kind*, id, name*, base_config, description, purpose, model}` |

## Settings

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/settings/attention` |  |  |
| `PUT /api/settings/attention` | Store `mode` and any of the numbers; null brings a default back. |  |
| `GET /api/settings/backend-types` | Return every backend type a backend record may use. |  |
| `GET /api/settings/backends` | Return all configured LLM backends, and the file they and the presets are in. |  |
| `POST /api/settings/backends` | Validate and persist an LLM backend record. | `{name*, backend_type, base_url, api_key_env, provider_name, provider_native_tools, api_dialect, parallel}` |
| `DELETE /api/settings/backends/{name}` | Delete a user's LLM backend, with `presets` its presets too. | `?presets` |
| `POST /api/settings/backends/{name}/look` | Say whether the address, the key and a model of a provider are right. | `?lang` `{model, key_id}` |
| `POST /api/settings/backends/{name}/models` | Read the named host provider's catalog without saving presets. | `?refresh, revalidate, lang` |
| `PUT /api/settings/backends/{name}/outage` | Change how a provider that does not answer is asked again. | `{enabled, tries, first_wait}` |
| `GET /api/settings/browser` | The switch, the state of the program, and what is kept of logins. | `?node` |
| `PUT /api/settings/browser` | Open the browser for every creature, or close it. | `?node` `{open*}` |
| `DELETE /api/settings/browser/logins` | Forget every login that is kept. | `?node` |
| `DELETE /api/settings/browser/program` | Delete the Chromium that was fetched. | `?node` |
| `PUT /api/settings/browser/program` | Take another browser from now on; logins of one are not in another. | `?node` `{program*}` |
| `POST /api/settings/browser/set-up` | Begin to fetch what is missing; `GET` tells the stage and how it ended. | `?node` `{chromium}` |
| `DELETE /api/settings/browser/sign-in` | Close that window. | `?node` |
| `POST /api/settings/browser/sign-in` | Open a window with the kept logins on the screen of that machine. | `?node` |
| `POST /api/settings/codex-login` | Run the Codex OAuth flow on the targeted node. | `?node` |
| `POST /api/settings/codex-login-stream` | Run a Codex sign-in as a line-delimited JSON event stream. | `?node, way` |
| `POST /api/settings/codex-reset-consume` | Redeem a Codex reset credit on the targeted node. | `?node` `{idempotency_key, credit_id}` |
| `GET /api/settings/codex-status` | Return Codex authentication status from the targeted node. | `?node` |
| `GET /api/settings/codex-usage` | Return live Codex rate limits and reset credits for the target node. | `?node` |
| `GET /api/settings/compact-idle` | The number of tokens, 0 for never, and the one that the switch sets. |  |
| `PUT /api/settings/compact-idle` | Store `tokens`; idle creatures follow it from their next idle time on. |  |
| `GET /api/settings/compact-model` | Return the model for the compactions of every creature, empty for its own. |  |
| `POST /api/settings/compact-model` | Choose the model for compactions; an empty name means the creature's own. | `{name*}` |
| `GET /api/settings/computer` | The choices, and under `known` every place with its state. | `?node` |
| `PUT /api/settings/computer` | Store `places`, `network` and `project_folder`, or some of them. | `?node` |
| `GET /api/settings/computer/desks` |  | `?node` |
| `DELETE /api/settings/computer/desks/{place}/{desk}` |  | `?node` |
| `DELETE /api/settings/computer/places/{place}` | Delete all desks of a place and what was set up for it. | `?node` |
| `POST /api/settings/computer/places/{place}/control` | Use a control that only this place has. | `?node` `{name*, value*}` |
| `GET /api/settings/computer/places/{place}/licences` | The licences of others that have to be accepted before the place is set up. | `?node` |
| `POST /api/settings/computer/places/{place}/set-up` | Begin to set a place up; `GET` tells its stage and how it ended. | `?node` `{accepted}` |
| `GET /api/settings/config-files` | List whitelisted configuration files without blocking the event loop. |  |
| `GET /api/settings/config-files/{name}/content` | Read one whitelisted configuration file through the I/O executor. |  |
| `PUT /api/settings/config-files/{name}/content` | Admin-gated write of one whitelisted configuration file. | `{content*, sha256_expected}` |
| `GET /api/settings/default-model` | The default model with its options, and whether it has one that is unknown. |  |
| `POST /api/settings/default-model` | Persist the default model, resolving the request to `provider/name`. | `{name*}` |
| `GET /api/settings/downloads` | `kind`, the addresses of one's own, and what comes from elsewhere here now. |  |
| `PUT /api/settings/downloads` | Store `kind` and `own`; null brings the default back. |  |
| `GET /api/settings/drives` | Return availability, enablement, and load status for the target node. | `?node` |
| `PUT /api/settings/drives` | Persist validated settings under an explicit optimistic precondition. | `?node` `{settings*, expected_revision, expected_exists}` |
| `POST /api/settings/drives/apply` | Apply persisted settings and report their actual live scope. | `?node` |
| `GET /api/settings/drives/config` | Return the target node's validated settings and revision. | `?node` |
| `GET /api/settings/drives/runtime-status` | Return the target node's currently running Drive runtime snapshot. | `?node` |
| `POST /api/settings/drives/validate` | Validate a candidate settings mapping against the target node. | `?node` `{settings*}` |
| `GET /api/settings/grok-status` | Return Grok subscription status from the node that will execute calls. | `?node` |
| `GET /api/settings/grok-usage` | Return live Grok CLI billing from the node that owns the credentials. | `?node` |
| `GET /api/settings/keys` | List configured provider keys on the targeted node without exposing secrets. | `?node` |
| `POST /api/settings/keys` | Persist a provider key on the target and refresh affected live providers. | `?node` `{provider*, key*, name}` |
| `DELETE /api/settings/keys/{provider}` | Remove a provider key on the target and refresh credential fallbacks. | `?node, id` |
| `PATCH /api/settings/keys/{provider}` | Change one key by its `id`, the `order` of all, or whether KT may `rotate` them. | `?node` `{id, key, name, order, rotate}` |
| `GET /api/settings/logs` | After how many days KT deletes a log file; 0 is never. |  |
| `PUT /api/settings/logs` | Store `keep_days`; null brings the default back. |  |
| `GET /api/settings/mcp` | Return all registered MCP server configurations. | `?node` |
| `POST /api/settings/mcp` | Validate and persist a complete MCP server registration. | `?node` `{name*, transport, command, args, env, url, headers, connect_timeout, cwd}` |
| `POST /api/settings/mcp/read` | The servers that a pasted text describes; nothing is saved. | `{text*}` |
| `DELETE /api/settings/mcp/{name}` | Delete a registered MCP server by immutable name. | `?node` |
| `PATCH /api/settings/mcp/{name}` | Overlay explicitly supplied fields onto an existing MCP server. | `?node` `{transport, command, args, env, url, headers, connect_timeout, cwd, based_on}` |
| `POST /api/settings/mcp/{name}/test` | Connect, list advertised tools, and disconnect. | `?node` `{transport, command, args, env, url, headers, connect_timeout, cwd}` |
| `GET /api/settings/mcp/{name}/usage` | List installed creatures and terrariums that reference this server. |  |
| `GET /api/settings/media` | Which converter that machine uses, and what there is to download. | `?node` |
| `DELETE /api/settings/media/converter` | Delete the converter that was downloaded; an installed one stays. | `?node` |
| `POST /api/settings/media/set-up` | Begin to download the converter; `GET` tells the stage and how it ended. | `?node` |
| `GET /api/settings/models` | Return the combined model catalog across configured backends. |  |
| `GET /api/settings/module-defaults` | Return catalog schemas with the defaults for new sessions. |  |
| `PUT /api/settings/module-defaults/{module_type}/{name}` | Save one module without applying anything to existing sessions. | `{values, enabled}` |
| `GET /api/settings/native-tools` | Return metadata for every provider-native built-in tool. |  |
| `GET /api/settings/node` | Whether creatures run in a process of their own, and what decides it. |  |
| `PUT /api/settings/node` | Store the values given; null brings a default back. |  |
| `GET /api/settings/pictures` | The default model, empty while the `usual` one draws, how many of the last pictures go along, and every picture model with what it can do. |  |
| `PUT /api/settings/pictures` | Store what is given; null for the usual model, or for as each creature decides. | `{model, last_pictures}` |
| `DELETE /api/settings/pictures/models` | Take a model that the user added out of the list. | `?provider*, model*` |
| `POST /api/settings/pictures/models` | Add a model to a provider; `format` is one of the provider's `formats` or empty for its usual. | `{provider*, model*, format}` |
| `GET /api/settings/prices` | What a million tokens of one model cost, and whether a subscription pays. | `?model*` |
| `GET /api/settings/profiles` | Return all configured model profiles in API form. |  |
| `POST /api/settings/profiles` | Validate and persist a model profile for an existing provider. | `{name*, model*, provider, create_only, catalog_model_id, max_context, max_output, context_window, temperature, reasoning_effort, service_tier, extra_body, provider_native_tools, api_dialect, variation_groups, context_aliases, background, takes, price}` |
| `DELETE /api/settings/profiles/{provider}/{name}` | Delete a provider-qualified model profile. |  |
| `GET /api/settings/session-summary` |  |  |
| `PUT /api/settings/session-summary` |  |  |
| `GET /api/settings/spawn` |  |  |
| `PUT /api/settings/spawn` | Store `first` and/or `ratio`; null brings a default back. |  |
| `GET /api/settings/ui-prefs` | Return the preferences as the device that asks has them. | `?known, screen` |
| `POST /api/settings/ui-prefs` | Keep preferences, those of a device for the device that asks. | `{values, told, screen}` |
| `GET /api/settings/voice` | The chosen model, empty while the `usual` one hears, every model there is, those for this computer with their downloads, and the user's own `words`. |  |
| `PUT /api/settings/voice` | Choose the model; null for the usual one. | `{model}` |
| `GET /api/settings/voice/local` | The models for this computer, and how far a download is. |  |
| `DELETE /api/settings/voice/local/{name}` | Delete a model, or with `stop` only break off its download. | `?stop` |
| `POST /api/settings/voice/local/{name}` | Begin to download a model; the list tells how far it is and how it ended. |  |
| `DELETE /api/settings/voice/models` | Take a model that the user added out of the list. | `?provider*, model*` |
| `POST /api/settings/voice/models` | Add a model to a provider. | `{provider*, model*}` |
| `POST /api/settings/voice/services` | Keep the key of a service that KT offers for speech. | `{service*, key*}` |
| `PUT /api/settings/voice/words` | Keep the names the user says, for this account. | `{words*}` |

## Setup

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/programs` | The programs with their state: whether each is there and signed in. | `?lang, node` |
| `DELETE /api/programs/{program}/kept` | Delete the program from the phone. |  |
| `GET /api/programs/{program}/kept` | How far a program is that KT installs itself, in its app on a phone. |  |
| `POST /api/programs/{program}/kept` | Install the program, or its newest version, or go on with it. |  |
| `POST /api/programs/{program}/kept/stop` | Break off the installation; what has arrived stays. |  |
| `POST /api/programs/{program}/prepare` | What a creature of `program` is started with: `creature`, `models`, `model`. | `?lang, node, wait, operation` |
| `DELETE /api/programs/{program}/sign-in` | End the program that waits for a login. |  |
| `GET /api/setup` | What the setup screen shows to this caller. | `?lang` |
| `POST /api/setup/answered` | Remember that the first question was answered. |  |
| `POST /api/setup/approvals` | Choose whether creatures ask before they change something; returns the choice. | `?lang` `{choice*}` |
| `POST /api/setup/code` | Hand the pasted code to a waiting sign-in. | `{attempt*, code*}` |
| `DELETE /api/setup/connect` | Stop the attempt, or put away how it ended; one named here only if it is that. | `?attempt` |
| `GET /api/setup/connect` | The attempt that runs or ended with a question, from its beginning on. | `?lang` |
| `POST /api/setup/connect` | Check one choice and save it once it answered, as lines of JSON. | `?lang` `{kind*, provider, key, base_url, model, api, same_computer, signed_in, way, after}` |
| `POST /api/setup/detect` | Look for logins, keys and servers on the host and return the view. | `?lang` |
| `POST /api/setup/dismiss` | Leave setup; it does not open by itself again. |  |
| `GET /api/setup/installs` | What the user asked KT to install and has not connected yet, with its state. | `?lang` |
| `DELETE /api/setup/installs/{name}` | Break off an installation; what has arrived stays for the next time. | `?lang` |
| `POST /api/setup/installs/{name}` | Install a program or a package, or go on with it; it needs no page to go on. | `?lang` |
| `GET /api/setup/offers` | The recommended packages this caller was not told of yet; none for one who may not install them. | `?lang` |
| `DELETE /api/setup/offers/{package}` | Do not mention a recommended package to this user again. |  |
| `POST /api/setup/offers/{package}` | Install a recommended package; `offer` as it is then, or the `problem`. | `?lang` |
| `POST /api/setup/quiet` | Take a line off the start page for good; what it is about stays as it is. | `{about*}` |
| `POST /api/setup/reopen` | Offer setup again. |  |
| `POST /api/setup/start` | Prepare the first creature and the practice folder; the screen opens the session. | `?lang` `{choice}` |
| `GET /api/setup/tutorial` | The practice session and the lesson the user is in. | `?lang` |
| `POST /api/setup/tutorial` | One step of the tutorial; returns the view, and in `todo` what the screen does. | `?lang` `{action*, demo, lesson}` |
| `POST /api/setup/withdraw` | Stop using the login of another application. | `{source*}` |

## What is open

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/audit` | Every finding, those that other people can use first. |  |
| `POST /api/audit/ask` | Have new sessions ask before creatures change something. | `{node}` |
| `POST /api/audit/forget` | Ask about a tool again that its session always allows. | `{node, creature*, tool*}` |

## Accounts and tokens

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/auth/access` | Whether the caller's account is limited, and then the folders open to it. |  |
| `GET /api/auth/accounts` | Whether people have accounts here, and the administrators, the oldest first. |  |
| `POST /api/auth/accounts/off` | Have nobody log in any more. |  |
| `POST /api/auth/accounts/on` | Have everybody log in from now on, and log the administrator in. | `{username*, password*, client_kind}` |
| `PUT /api/auth/admin/registration` | Choose who may make an account, from the next request on. | `{mode*}` |
| `POST /api/auth/admin/rotate-admin-token` | Rotate the admin token and require it for subsequent mutations. |  |
| `POST /api/auth/admin/rotate-host-token` | Rotate the host token and require it on every subsequent request. |  |
| `GET /api/auth/admin/token-status` | Return enabled flags and short token tails without exposing full secrets. |  |
| `GET /api/auth/capabilities` | Advertise non-secret authentication requirements before login. |  |
| `PUT /api/auth/contact` | Set the line that the login page and refusals show; anybody can read it. | `{contact}` |
| `POST /api/auth/first-admin` | Create the first administrator and start a session; 404 once there is one. | `{username*, password*, client_kind}` |
| `GET /api/auth/host` | Name this host to a caller with its token, and tell what the logins sent are worth. |  |
| `GET /api/auth/invitations` |  |  |
| `POST /api/auth/invitations` |  | `{role, kind, folders, expires_in_hours}` |
| `DELETE /api/auth/invitations/{invite_id}` |  |  |
| `POST /api/auth/login` | Verify credentials and start a session. | `{username*, password*, client_kind}` |
| `GET /api/auth/logins` | Where the account is logged in, and its API tokens, the last used first. |  |
| `DELETE /api/auth/logins/{login_id}` | End one of them, also what it has open. |  |
| `POST /api/auth/logout` | End the login that asks, also what it has open, and clear the cookie. |  |
| `GET /api/auth/me` | The signed-in user; a browser's cookie then lasts as long as its session. |  |
| `POST /api/auth/me/password` | Set a new password, which ends every other login with a browser. | `{current_password*, new_password*}` |
| `POST /api/auth/register` | Create an account under registration policy and start its first session. | `{username*, password*, invitation_token, client_kind}` |
| `POST /api/auth/socket-ticket` | A ticket that opens the WebSocket at `path` once, with the caller's rights. | `{path*}` |
| `GET /api/auth/tokens` |  |  |
| `POST /api/auth/tokens` |  | `{name*}` |
| `DELETE /api/auth/tokens/{token_id}` |  |  |
| `GET /api/auth/users` |  |  |
| `POST /api/auth/users` |  | `{username*, password*, role, kind, folders}` |
| `GET /api/auth/users/space` | What KT keeps for each account on the disk, deleted ones included; reads every folder. |  |
| `DELETE /api/auth/users/{user_id}` |  |  |
| `PATCH /api/auth/users/{user_id}` | Change an account; its running creatures follow at once. | `{role, is_active, kind, folders, password}` |

## Use from other devices

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/remote-access` | The switch, the code to scan, a device that waits, and the allowed devices. |  |
| `POST /api/remote-access/agents/close` | Shut agents out at one address, or everywhere without a way; paired devices keep an address they use as well. | `{way}` |
| `POST /api/remote-access/agents/expect` | The user adds an agent now: the pages ask by themselves when it comes. |  |
| `POST /api/remote-access/agents/folders` | Let agents start in a folder. | `{path*}` |
| `DELETE /api/remote-access/agents/folders/{name}` | Take a folder off the list and end what agents run in it; its files stay. |  |
| `POST /api/remote-access/agents/keys` | Make an address with a key for an agent that cannot sign in. | `{name, way}` |
| `POST /api/remote-access/agents/open` | Start opening a way for agents; the status tells how it goes. | `{way*}` |
| `POST /api/remote-access/agents/requests/{request_id}` | Allow or refuse an agent that waits. | `{allow*}` |
| `DELETE /api/remote-access/agents/{agent_id}` | Shut one agent out; to come back it has to be allowed again. |  |
| `PATCH /api/remote-access/agents/{agent_id}` | Give an agent a screen or the whole KT, or take it back. | `{screen, manage}` |
| `GET /api/remote-access/agents/{agent_id}/address` | The address of an agent with a key; whoever knows it is that agent. |  |
| `POST /api/remote-access/close` | Close a way, or every one without a way; the devices that use it are cut off. | `{way}` |
| `POST /api/remote-access/code` | Show a code for one more device. |  |
| `DELETE /api/remote-access/devices/{device_id}` | Forget a device and end what it has open. |  |
| `POST /api/remote-access/machines/close` | Close one way, or every one without a way; the machines that came by it are away until it opens again, and stay paired. | `{way}` |
| `POST /api/remote-access/machines/code` | Show a code for one more machine. | `{account}` |
| `POST /api/remote-access/machines/open` | Start opening one way for paired machines; the page of KT is not reachable there. | `{way*}` |
| `DELETE /api/remote-access/machines/{machine_id}` | Take a machine away: its connection ends now, and its key is good for nothing. |  |
| `GET /api/remote-access/mine` | The open address, the caller's code and waiting phone, and their phones. | `?page` |
| `POST /api/remote-access/mine/code` | Show the caller a code for one phone of theirs; 409 while no address is open. | `{page}` |
| `DELETE /api/remote-access/mine/devices/{device_id}` | Forget a phone of the caller and end what it has open. |  |
| `POST /api/remote-access/mine/requests/{request_id}` | Allow or refuse the phone that brought the caller's code. | `{allow*}` |
| `POST /api/remote-access/open` | Start opening one way; the status tells how it goes. | `{way*}` |
| `POST /api/remote-access/pages/code` | Show a code that lets one page of another website in. | `{page, here}` |
| `POST /api/remote-access/public` | Let requests from the internet in without a login of KT, or refuse them again. | `{allow*, name}` |
| `POST /api/remote-access/requests/{request_id}` | Allow or refuse the device, page or machine that waits; a machine works for the account of who allows it, unless its code was made for another one. | `{allow*}` |
| `GET /api/remote-access/self` | How the asking page reaches this server: at the computer, paired, or neither. |  |
| `POST /api/remote-access/self/elsewhere` | Let the paired device that asks use another open address too. | `{address*}` |
| `POST /api/remote-access/self/leave` | Forget the paired device or page that asks. |  |
| `POST /api/remote-access/ways/{way_id}/download` | Get the program a way needs; asked for only after the user agreed. |  |
| `POST /api/remote-access/ways/{way_id}/login` | Open the login page of the company a fixed address belongs to. |  |
| `DELETE /api/remote-access/ways/{way_id}/setup` | Forget a fixed address here; it stays in the user's account. |  |
| `POST /api/remote-access/ways/{way_id}/setup` | Take what the user typed for a fixed address; a key is never returned. | `{name, key, program}` |

## Notifications while KT is closed

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/push` | The key a browser subscribes with, the devices that get notifications and the ids of those that were switched off. |  |
| `PUT /api/push/devices` | Send notifications to the browser that asks, also while no page is open. | `{endpoint*, keys*, key*, words, waiting, ended, told, given, works, preview, answers, was}` |
| `DELETE /api/push/devices/{device_id}` | Send a device of the caller nothing any more. |  |
| `POST /api/push/devices/{device_id}/try` | Send a device a notification now; `trouble` says why that did not work. |  |
| `GET /api/push/now` | What waits, what goes on and what the Gems found, in short, see `~kohakuterrarium.api.push.at_a_glance.at_a_glance`. |  |

## Machines

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/lab/clients/at-login` | Whether each worker starts when its user logs in; for one that is away, the last answer. | `?account` |
| `GET /api/lab/clients/blocklist` | Return the names of the blocked workers. | `?account` |
| `DELETE /api/lab/clients/blocklist/{node_id}` | Let the worker `node_id` and its machine join again. | `?account` |
| `DELETE /api/lab/clients/{node_id}` | Take a machine that is away off the list of machines, until it connects again. | `?account` |
| `PUT /api/lab/clients/{node_id}/at-login` | Switch it on a connected worker, which runs on; returns what holds then. | `?account` `{on*}` |
| `POST /api/lab/clients/{node_id}/block` | Keep out the machine of worker `node_id`, under any name; evict it if connected. | `?account` `{reason}` |
| `POST /api/lab/clients/{node_id}/connect-again` | Let a worker that was disconnected here join at its next try, within seconds when it runs. | `?account` |
| `POST /api/lab/clients/{node_id}/disconnect` | Disconnect a worker, which stays off until the user here or there wants it back. | `?account` |
| `GET /api/lab/joined` | The hosts this computer joined and how each stands, and the number to compare while one is asked. |  |
| `POST /api/lab/joined` | Bring a code to a host; it starts here once somebody there allows it. | `{address*, code*, name}` |
| `DELETE /api/lab/joined/asking` | Wait for the answer of a host no more. |  |
| `DELETE /api/lab/joined/{pairing}` | End the work for a host; without `told` its user has to remove the computer. |  |
| `PUT /api/lab/joined/{pairing}/address` | Look for a host at its new address, once it proved there that it is the same. | `{address*}` |
| `POST /api/lab/joined/{pairing}/again` | Come back after the user of the host disconnected this computer, or after the worker ended here. |  |
| `PUT /api/lab/joined/{pairing}/at-login` | Whether this computer joins again whenever its user logs in. | `{on*}` |
| `GET /api/lab/joining` | Whether other machines may join, where, what is in the way, and who is here. |  |
| `PUT /api/lab/joining` | Open, close or move the address for other machines; it holds at once. | `{on, place, port, address}` |
| `GET /api/lab/joining/token` | The token machines of the caller, or of `account`, join with. | `?account` |
| `POST /api/lab/pairing-tokens/rotate` | Install a fresh token for new joins, for the caller or for `account`, also while no address is open. | `?account` |
| `GET /api/lab/ssh` | Each server and how it stands. |  |
| `POST /api/lab/ssh` | Make a server a machine: KT logs in, installs itself if it has to and connects. | `{text*, folder, account}` |
| `POST /api/lab/ssh/{server_id}/again` | Do not wait for the next try. |  |
| `POST /api/lab/ssh/{server_id}/key` | Accept the key of the server that the user has seen. | `{key*}` |
| `POST /api/lab/ssh/{server_id}/remove` | Have a server be no machine any more, and with `there` delete KT at it. | `{there, anyway}` |
| `GET /api/lab/status` | Return lab mode, bind address, and the workers of the caller or `account`. | `?account` |
| `GET /api/node` | Whether the process that runs the creatures is ready, busy or stopped, and whether another KT was installed since this one started. |  |
| `GET /api/node/losses` | What a restart of the creatures ends for good; their sessions come back. |  |
| `POST /api/node/restart` | Close the sessions, and bring them back in a new process. |  |
| `POST /api/node/start` | Start a stopped process now, before its next try. |  |
| `GET /api/nodes` | List this computer and the connected workers with best-effort creature counts. |  |
| `POST /api/nodes/{node_id}/deploy/creature` | Copy a local creature workspace to a worker and return its remote path. | `{workspace_path*}` |
| `GET /api/nodes/{node_id}/status` | Return one node's status, creature count, and optional Drive state. |  |

## The installation

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/app/at-login` | Whether it can start at login, whether it does, and whether the caller may switch it. |  |
| `PUT /api/app/at-login` | Switch it; the server itself runs on. | `{on*}` |
| `POST /api/app/check` | Probe what would be installed without doing it. |  |
| `POST /api/app/feeds/probe` | Fetch the channel manifest and list compatible releases newest first; for a package those for every Python, as it brings its own. |  |
| `GET /api/app/newer` | What the page tells unasked, by the `mode` of updates: a newer `release`, unless the next start installs it, and the desktop app, `shell`, when it has changed since the one that runs this release. |  |
| `GET /api/app/old-copies` | Older releases of KT and libraries for another Python that this KT can do without. |  |
| `POST /api/app/old-copies/delete` | Delete them; the new list, with the ids of those a program uses in `kept`. | `{ids*}` |
| `POST /api/app/open-session` | Make a `.kohakutr` file of the server's machine available as a saved session. | `?wait, operation` `{path*}` |
| `POST /api/app/restart` | End this background server and start the KT that is installed now, with the same options; sessions are saved, and come back as after any restart. |  |
| `POST /api/app/rollback` | Roll a launcher-managed installation back to its previous pointer. |  |
| `GET /api/app/runtime` | Return the active release, the installed ones and the shipped one. |  |
| `GET /api/app/secret-store` | Report the chosen key store and whether a system keychain can be used. |  |
| `POST /api/app/secret-store` | Move every stored API key to the key file or the system keychain. | `{mode*}` |
| `GET /api/app/settings` | Return launcher settings in their public representation. |  |
| `PUT /api/app/settings` | Validate, persist, and return public launcher settings. |  |
| `GET /api/app/shims` | Report whether the terminal commands are installed and reachable. |  |
| `POST /api/app/shims/install` | Write the launcher scripts and optionally put their directory on PATH. | `{add_to_path}` |
| `POST /api/app/shims/uninstall` | Remove the launcher scripts this app wrote, and optionally the PATH entry. | `{remove_from_path}` |
| `GET /api/app/state` | Return installed versions, active version, settings, and platform state. |  |
| `POST /api/app/update` | Validate update eligibility and return the progress WebSocket path. |  |

## Interfaces of packages

| Route | Purpose | Takes |
|---|---|---|
| `POST /api/extensions/owner/call` | Run the owner's `ui_call(action, args)`. | `{owner*, session_id, creature_id, action*, args}` |
| `POST /api/extensions/owner/state` | The owner's `ui_state()`. | `{owner*, session_id, creature_id}` |
| `GET /api/extensions/ui` | Every installed package's UI contributions and whether each is live. |  |
| `POST /api/extensions/ui/asset-token` | A short-lived token for one package's `/api/ext/<pkg>/ui/<token>/<file>` URLs. | `{package*}` |
| `PUT /api/extensions/ui/{package}` | Enable or disable a package's UI; `enabled: null` restores the default. | `{enabled}` |

## Health, numbers, graph

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/attach/policies/{creature_id}` | Return order-stable attachment policy codes for a creature or graph. |  |
| `GET /api/attach/session_policies/{session_id}` | Return attachment policy codes for a local or worker-hosted graph. |  |
| `GET /api/metrics/snapshot` | Return aggregator metrics augmented with current runtime gauges. |  |
| `GET /api/runtime/graph` | Return normalized live graphs from all services. |  |
| `GET /healthz` | Liveness: process is up and serving HTTP; `model` tells a scripted server. | `?process` |
| `GET /readyz` | Report whether all mode-specific services can accept work. |  |

## WebSockets

| Route | Purpose | Takes |
|---|---|---|
| `WS /ws/app/update` | Stream an eligible launcher update or close with a mode-specific refusal. |  |
| `WS /ws/changes` | Tell the client which of the kinds it watches changed. |  |
| `WS /ws/daemon/logs` | Send a filtered log backlog and optionally follow new entries. |  |
| `WS /ws/extensions/owner` | Multiplexed push channel: one socket carries every owner subscription. |  |
| `WS /ws/files/{agent_id}` | Watch file changes in a creature's working directory. |  |
| `WS /ws/logs` | The last lines of the server and of the caller's node process, then new ones. |  |
| `WS /ws/page` | Let the managers of the account know this page while it is open. |  |
| `WS /ws/programs/{program}/sign-in` | The login of a program that KT keeps on this phone, in its own terminal. |  |
| `WS /ws/runtime/graph` | Stream runtime graph events for graph-editor data wiring. |  |
| `WS /ws/sessions/{session_id}/creatures/{creature_id}/chat` | Bidirectional engine-backed chat for one creature. |  |
| `WS /ws/sessions/{session_id}/observer` | Stream every shared-channel message from a session in real time. |  |
| `WS /ws/sessions/{session_name}/events` | Stream the new events of a session of the caller's account. |  |
| `WS /ws/sessions/{session_name}/memory/build` | Build the index of a session; a session takes one build at a time. |  |
| `WS /ws/sessions/{session_name}/search/build` | Build the index of a session; a session takes one build at a time. |  |
| `WS /ws/sessions/{sid}/creatures/{cid}/pty` | Interactive terminal in the working directory of a creature. |  |
| `WS /ws/sessions/{sid}/creatures/{cid}/screen` | The live screen of a creature, its desktop or its browser, with take-over. |  |
| `WS /ws/settings/browser/sign-in` | The browser that keeps the logins of the creatures, live, to sign in with. |  |

## Second addresses

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/configs/commands` | List builtin slash commands with aliases and access layers. |  |
| `GET /api/configs/creatures` | Discover configurations for the selected execution node. | `?on_node` |
| `GET /api/configs/creatures/before-start` | The description of a creature or recipe, and when it would first wake by itself. | `?path*` |
| `GET /api/configs/models` | Load profile availability without blocking the event loop on config reads. |  |
| `GET /api/configs/server-info` | Return server environment info (cwd, platform, etc.). | `?on_node` |
| `GET /api/configs/server-info/diagnostics` | Return a paste-ready snapshot of runtime, paths, and daemon state. |  |
| `GET /api/configs/terrariums` | Scan configured roots without blocking the event loop on filesystem I/O. |  |
| `GET /api/persistence/artifacts/{session_name}/artifact-path/{filepath}` | Report the absolute local path of a session artifact. |  |
| `GET /api/persistence/artifacts/{session_name}/artifacts/{filepath}` | Serve a session artifact while enforcing directory containment. | `?small` |
| `POST /api/persistence/fork/{session_name}/fork` | Fork a session at `at_event_id`, or after `at_turn`, into a new store. | `{at_event_id, at_turn, agent, branch, mutate, name}` |
| `GET /api/persistence/history/{session_name}/history` | Return session metadata and available read-only history targets. |  |
| `GET /api/persistence/history/{session_name}/history/{target}` | Return one bounded history page for an agent, root, or channel target. | `?paged, stream, limit, before, after, history_id, shared_paths, around` |
| `GET /api/persistence/history/{session_name}/history/{target}/detail` | Retrieve the full value for a saved or live-store history preview. | `?stream*, ref*, history_id*` |
| `POST /api/persistence/resume/{session_name}/resume` | Resume a session once, for all who ask for it. | `?wait, operation` `{on_node, members, pwd, workspace_overrides, member_workspace_overrides, member_pwd_overrides, image_repair_confirmation, member_image_repair_confirmations}` |
| `POST /api/persistence/resume/{session_name}/resume/preflight` | Inspect local session workspaces without creating a runtime. | `{on_node, members, pwd, workspace_overrides, member_workspace_overrides, member_pwd_overrides}` |
| `GET /api/persistence/saved` | List indexed sessions with search, sorting, facets, and pagination. | `?limit, offset, search, refresh, full_rescan, sort, order, status, config_type, node_id, project, after, before, creature, gems, read, hidden, studio, pinned_first` |
| `GET /api/persistence/saved/bud-copies` | The copies of Git projects that buds work in, on this computer. |  |
| `POST /api/persistence/saved/bud-copies/delete` | Delete those of the copies `ids` in which nothing is lost, with their branches. | `{ids*}` |
| `GET /api/persistence/saved/choices` | What the list can be narrowed to: `oldest`, a time, and `creatures` by name. |  |
| `GET /api/persistence/saved/disk-usage` | What the caller's saved sessions take on the disk: files in use, old files, search, media. |  |
| `GET /api/persistence/saved/left-files` | The files that sessions left behind and no saved session shows any more. |  |
| `POST /api/persistence/saved/left-files/delete` | Delete the left files of these `ids`; returns the list, and `kept` ids. | `{ids*}` |
| `GET /api/persistence/saved/old-files` | The files of an older format whose sessions go on in a newer file beside them. |  |
| `POST /api/persistence/saved/old-files/delete` | Delete the old files of these `ids`; returns the list, and what is `kept`. | `{ids*}` |
| `GET /api/persistence/saved/reading` | How far the first look at the session files after a start is. |  |
| `GET /api/persistence/saved/stats` | Return aggregations over the sessions of the caller's list. |  |
| `DELETE /api/persistence/saved/{session_name}` | Delete every file belonging to one logical saved session. | `?artifacts, team, for_good, wait, operation` |
| `GET /api/persistence/saved/{session_name}/deletion` | What deleting a session concerns: its other files, its pearls, its machine. | `?team` |
| `GET /api/persistence/viewer/{session_name}/calls/{job_id}` | One call with all of its arguments and its result, or a piece of its whole output. | `?agent*, inside, line, nth, at` |
| `GET /api/persistence/viewer/{session_name}/diff` | Return a structured diff of one conversation against another session. | `?other*, agent` |
| `GET /api/persistence/viewer/{session_name}/drives` | Return persisted Drive records for a saved or live session. |  |
| `GET /api/persistence/viewer/{session_name}/events` |  | `?agent, turn_index, types, from_ts, to_ts, limit, cursor` |
| `GET /api/persistence/viewer/{session_name}/exchanges` | The last `limit` quoted exchanges of the primary (or given) agent. | `?agent, limit` |
| `GET /api/persistence/viewer/{session_name}/export` | Stream a session transcript in `md`, `html`, or `jsonl`. | `?format, agent` |
| `GET /api/persistence/viewer/{session_name}/file` | The session as one file, also while it runs; a damaged one as it is. | `?whole` |
| `GET /api/persistence/viewer/{session_name}/summary` | Totals and hot turns; `only=subagents` gives just what those used and, in `left`, each creature that left. | `?agent, only` |
| `GET /api/persistence/viewer/{session_name}/timeline` | Compact per-event timing spans for the trace-tab lane overview. | `?agent, limit, after` |
| `GET /api/persistence/viewer/{session_name}/tree` | The session with its forks, attached agents and what was merged into it. |  |
| `GET /api/persistence/viewer/{session_name}/turns` |  | `?agent, from_turn, to_turn, limit, offset, aggregate` |
| `GET /api/registry` | List installed catalog entries without blocking the event loop. |  |
| `POST /api/registry/bring` | Install a package of this computer on `on_node`, as it is here. | `{name*, on_node*}` |
| `POST /api/registry/install` | Install a package; `notes` are what there is to tell about it. | `{url*, name}` |
| `GET /api/registry/newer` | The packages that an update of all brings forward, as far as KT knows; a git repository has no `version`. |  |
| `POST /api/registry/uninstall` | Uninstall a package by name, from this machine or `on_node`; `notes` say where changed files of it are kept. | `{name*, on_node}` |
| `POST /api/registry/update-all` | Update every git-backed installed package; returns a summary. |  |
| `POST /api/registry/{name}/copy` | Copy a creature or module of a package into the caller's own project. | `{kind*, name*}` |
| `GET /api/registry/{name}/files` |  |  |
| `GET /api/registry/{name}/files/{path}` |  |  |
| `PUT /api/registry/{name}/files/{path}` |  | `{content*, sha256_expected}` |
| `GET /api/registry/{name}/parts` | The creatures and modules of a package, and what a change of them means. |  |
| `POST /api/registry/{name}/update` | Update a package of this machine or `on_node` and surface updater failures. | `?on_node` |
| `GET /api/studio/catalog/embedding_presets` | List embedding presets grouped by provider family. |  |
| `GET /api/studio/catalog/inputs` |  |  |
| `GET /api/studio/catalog/models` | List configured LLM profiles. |  |
| `GET /api/studio/catalog/outputs` |  |  |
| `GET /api/studio/catalog/plugin_hooks` |  |  |
| `GET /api/studio/catalog/plugins` | Builtin + workspace + installed-package plugins, each with its hooks. |  |
| `GET /api/studio/catalog/sizes` | Tokens that each tool, sub-agent and trigger adds to every request, by name. |  |
| `GET /api/studio/catalog/subagents` |  |  |
| `GET /api/studio/catalog/subagents/{name}/doc` |  |  |
| `GET /api/studio/catalog/tools` | Builtin + workspace + installed-package tools. |  |
| `GET /api/studio/catalog/tools/{name}/doc` |  |  |
| `GET /api/studio/catalog/triggers` | Universal setup-tool triggers + workspace + package triggers. |  |
| `GET /api/studio/creatures` |  |  |
| `POST /api/studio/creatures` |  | `{name*, base_config, description, starter, purpose, model, fork_from}` |
| `DELETE /api/studio/creatures/{name}` | Delete a creature with all that is in its folder; its conversations go on. | `?for_good` |
| `GET /api/studio/creatures/{name}` |  |  |
| `PUT /api/studio/creatures/{name}` |  | `{config, prompts, removed, seen}` |
| `POST /api/studio/creatures/{name}/copy` | Copy a creature of the open workspace into the caller's own project. |  |
| `GET /api/studio/creatures/{name}/prompts/{rel}` |  |  |
| `PUT /api/studio/creatures/{name}/prompts/{rel}` |  | `{content*}` |
| `GET /api/studio/deleted` | What can still come back, the last one first: `{items, bytes, days}`. |  |
| `POST /api/studio/deleted/delete` | Delete them for good; the list that is left, and `failed`. | `{ids}` |
| `POST /api/studio/deleted/restore` | Bring them back to where they were. | `{ids}` |
| `POST /api/studio/module_schema` |  | `{kind*, name, type, module, class_name}` |
| `POST /api/studio/modules/tools/{name}/try` | Call the saved tool once; `{ok, output, error, line, seconds}`. | `{args, pwd}` |
| `GET /api/studio/modules/{kind}` |  |  |
| `POST /api/studio/modules/{kind}` |  | `{name*, template, description, plug_into}` |
| `DELETE /api/studio/modules/{kind}/{name}` | Delete a part with the files beside it; `users` are who names it. | `?for_good` |
| `GET /api/studio/modules/{kind}/{name}` |  |  |
| `PUT /api/studio/modules/{kind}/{name}` |  | `{mode, form, execute_body, raw_source}` |
| `POST /api/studio/modules/{kind}/{name}/check` | Compile and load the saved module as a creature would; `{ok, errors, loaded}`. |  |
| `POST /api/studio/modules/{kind}/{name}/copy` | Copy a module of the open workspace into the caller's own project. |  |
| `GET /api/studio/modules/{kind}/{name}/doc` |  |  |
| `PUT /api/studio/modules/{kind}/{name}/doc` |  | `{content}` |
| `POST /api/studio/modules/{kind}/{name}/plug` | Wire the module into the named workspace creatures. | `{creatures*}` |
| `POST /api/studio/modules/{kind}/{name}/unplug` | Remove the module from the named workspace creatures. | `{creatures*}` |
| `POST /api/studio/modules/{kind}/{name}/view` | Unsaved edits as source and as form: what a save would write, not written. | `{mode, form, execute_body, raw_source}` |
| `GET /api/studio/modules/{kind}/{name}/wiring` | How a creature config loads this module, and which creatures do. |  |
| `POST /api/studio/raise/creatures` | Make an empty creature under a name that is free, for the keeper to fill. | `{wish}` |
| `GET /api/studio/raise/faces` | The id of the picture of every creature of the workspace, by their folders. |  |
| `GET /api/studio/raise/sessions/{session_id}` | The name its team would be saved under, and whether that is taken. |  |
| `POST /api/studio/raise/sessions/{session_id}/creature` | Make a creature of one in the session, with a file of what was said. | `{creature_id*}` |
| `POST /api/studio/raise/sessions/{session_id}/team` | Save the team as a recipe; 409 for a name that has one, without `replace`. | `{name*, replace}` |
| `GET /api/studio/raise/{of}` | Which creatures wait for the user (`asks`) or are at work (`busy`). |  |
| `GET /api/studio/raise/{of}/{name}` | Both conversations of a creature; `moved_to` alone when it has another name, and `became` alone for a team that is that one creature again. |  |
| `POST /api/studio/raise/{of}/{name}/back-to-one` | Raise only the creature again that the team grew from; its trial goes on, and the files of the others stay in the workspace. | `{as_before}` |
| `GET /api/studio/raise/{of}/{name}/before` | The creature as it was when the user last asked the keeper for something; with `member` that one of a team, and without it also which `members` changed. | `?member` |
| `DELETE /api/studio/raise/{of}/{name}/compare` | Leave the comparison; the creature stays as it is. |  |
| `POST /api/studio/raise/{of}/{name}/compare` | Load two generations beside each other; an empty one is the present state. | `{left, right, without}` |
| `POST /api/studio/raise/{of}/{name}/compare/say` | Give both the same messages, one after the other. | `{messages*}` |
| `GET /api/studio/raise/{of}/{name}/generations` | The generations of a creature, the newest first, and what it was tried with. |  |
| `POST /api/studio/raise/{of}/{name}/generations/{generation}` | Make the creature what it was in a generation, and end the comparison. | `?member` |
| `GET /api/studio/raise/{of}/{name}/generations/{generation}/changes` | What is different in a generation from another one, or from the one before it. | `?since, member` |
| `POST /api/studio/raise/{of}/{name}/members` | Raise one creature more; a single one becomes a team with it, and its trial goes on there. | `{name*, description, uses, channels}` |
| `DELETE /api/studio/raise/{of}/{name}/members/{member}` | Take a creature out of the team; its files stay. |  |
| `POST /api/studio/raise/{of}/{name}/members/{member}/name` | Give a creature of the team another name, and its folder in the workspace too. | `{name*, description}` |
| `POST /api/studio/raise/{of}/{name}/name` | Give the creature another name; its conversations go along. | `{name*, description}` |
| `POST /api/studio/raise/{of}/{name}/open` |  | `{kind*, grows}` |
| `GET /api/studio/raise/{of}/{name}/parts/{kind}/{part}` | One tool, sub-agent, plugin or skill: what it is for, its code, who uses it. | `?creature` |
| `PUT /api/studio/raise/{of}/{name}/parts/{kind}/{part}` | Write a part whose code is in the workspace; the answer is that of the GET. | `{source, form, prompt, description, body, creature}` |
| `POST /api/studio/raise/{of}/{name}/restore` | Make files of the creature what they were then. | `{files, member, talk}` |
| `POST /api/studio/raise/{of}/{name}/shown` | The page has `what` of the creature open; the keeper hears it with the next message of the user. | `{what}` |
| `GET /api/studio/raise/{of}/{name}/sizes` | Tokens of each part that the loaded trial reads with every request. | `?creature` |
| `GET /api/studio/raise/{of}/{name}/skills` | The skills of a creature with their text. | `?creature` |
| `POST /api/studio/raise/{of}/{name}/start-over` |  | `{kind*}` |
| `GET /api/studio/raise/{of}/{name}/team` | What a team is for, who is in it, and its channels and wires. |  |
| `GET /api/studio/raise/{of}/{name}/tools/{tool}` | What a tool of the creature on trial says of itself and takes, which loads the trial: `{description, params, fault}`. | `?creature` |
| `POST /api/studio/raise/{of}/{name}/tools/{tool}/try` | Call a tool once as the creature on trial; `{ok, output, error, line, seconds}`. | `{args, creature}` |
| `GET /api/studio/raise/{of}/{name}/trials` | Every trial of a creature with its last exchanges, and what they all cost. | `?count, said` |
| `POST /api/studio/raise/{of}/{name}/values` | Keep values for the `${VAR}` of its config in the key store of KT. | `{values*}` |
| `POST /api/studio/raise/{of}/{name}/wake` | Send the trial now what one of its timers or schedules sends when it is due. | `{trigger*, creature}` |
| `POST /api/studio/raise/{of}/{name}/works-in` | Have the trial work in another folder. | `{folder*}` |
| `GET /api/studio/skills` | List skills discoverable from the workspace context with persisted state. |  |
| `POST /api/studio/skills/{name}/toggle` | Flip and persist the enabled state of a discoverable skill. |  |
| `DELETE /api/studio/teams/{name}` | Delete a team, by the name of its folder. | `?for_good` |
| `GET /api/studio/templates` |  |  |
| `POST /api/studio/templates/render` |  | `{id*, context}` |
| `POST /api/studio/validate/creature` | Run pydantic + reference validation over a creature config. | `{config}` |
| `POST /api/studio/validate/module` | Validate a catalog module's kind and Python syntax. | `{kind*, source*}` |
| `GET /api/studio/workspace` |  |  |
| `POST /api/studio/workspace/close` |  |  |
| `POST /api/studio/workspace/manifest/sync` |  | `{kind*, name*}` |
| `POST /api/studio/workspace/open` |  | `{path*, unless_open}` |
| `POST /api/studio/workspace/package` | Make a package of parts of the open workspace, and link it as an installed one. | `{name*, folder*, parts}` |
| `GET /api/studio/workspace/project` |  |  |

## `/api/happenings`

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/happenings` |  |  |
| `POST /api/happenings` | Wake who waits for it. | `{source*, what*, which, at}` |

## `/api/lessons`

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/lessons` | `new`, `way` and the ids of the lessons `seen`. |  |
| `POST /api/lessons/way` | Remember what the user wanted first. | `{way}` |
| `POST /api/lessons/{lesson}` | Remember that a lesson is shown; `begins` says whether it may be now. | `{by_itself}` |

## `/api/pearls`

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/pearls` | The newest version of each pearl, those changed last first. | `?search, title_only, kind, project, limit, offset, refresh` |
| `DELETE /api/pearls/{session_name}/{creature}/{pearl_id}` | Delete a pearl with every version, by the names its row in the list has. |  |
| `GET /api/pearls/{session_name}/{creature}/{pearl_id}` | One pearl with its versions, by the names of its row; nothing is started for it. |  |
| `GET /api/pearls/{session_name}/{creature}/{pearl_id}/give` | What a copy of the pearl would bring from `outside` its creature's folder. |  |
| `POST /api/pearls/{session_name}/{creature}/{pearl_id}/give` | Copy the newest version, with what a page keeps, to the pearls of the person `to`. | `{to*}` |
| `POST /api/pearls/{session_name}/{creature}/{pearl_id}/messages` | Send a page's message to its creature, which has to run; returns the `status`. | `{name*, data, origin}` |
| `POST /api/pearls/{session_name}/{creature}/{pearl_id}/state` | Merge `state` into what a page keeps, whether the session runs or not. | `{state*}` |
| `POST /api/pearls/{session_name}/{creature}/{pearl_id}/versions` | Append the user's own version, whether the session runs or not. | `{based_on*, content, title}` |
| `GET /api/pearls/{session_name}/{creature}/{pearl_id}/versions/{version_id}` | One version; a page comes with its source, data and saved state. |  |
| `GET /api/pearls/{session_name}/{creature}/{pearl_id}/versions/{version_id}/content` | The version's content file. |  |
| `POST /api/pearls/{session_name}/{creature}/{pearl_id}/versions/{version_id}/restore` | Append an earlier version as the newest one; returns the updated pearls. |  |

## `/api/places`

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/places` | The saved places, the machines that call, and the image of a new container. |  |
| `POST /api/places` | Save a place under a name; `was` is the name of the entry to change. | `?was` `{text*, name*, for_accounts, made_here}` |
| `GET /api/places/at` | The names of the creatures that work at the saved place `name` now. | `?name*` |
| `DELETE /api/places/callers/{name}` | Let a machine that calls go; it does not come back by itself. |  |
| `POST /api/places/calls` | The line to paste into a terminal of another computer, for each address; without an address `lines` is empty and the user opens one first. | `{name, address}` |
| `GET /api/places/calls/{code}` | Whether a machine used the code: `waiting`, `used` with its `name`, `over`. |  |
| `POST /api/places/check` | Whether a place answers: `ok` with `about` and `ms`, or the `reason`. | `{text*, node, key}` |
| `GET /api/places/containers` | The containers there, or why there are none to show. | `?node` |
| `POST /api/places/containers` | Make a container to work in; a job whose result has its `text`. | `{image, node}` |
| `POST /api/places/know-host` | Accept the key of a server, as `check_place` told it. | `{text*, node, key}` |
| `GET /api/places/package-tools` | The tools of a creature that only the switch for packages lets go on. | `?config_path*, node` |
| `DELETE /api/places/{name}` | Take a place off the list. | `?clean` |

## `/api/sidebar`

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/sidebar` | `{open, projects, recent}`. | `?recent` |

## `/api/usage`

| Route | Purpose | Takes |
|---|---|---|
| `GET /api/usage` | Return tokens and cost since a moment, in total and by session, largest first. | `?since*` |
| `GET /api/usage/plan` | The limits of the subscription of a provider, by the machine's own sign-in. | `?provider*, node` |
| `POST /api/usage/plan/reset-card` | Use up a reset card of a subscription, which cannot be undone. | `?node` `{provider*, card*}` |
| `GET /api/usage/report` | The use of the last `days` days as `text`, as `kt usage` prints it. | `?days, language` |
