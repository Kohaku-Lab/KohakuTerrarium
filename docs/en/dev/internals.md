---
title: Internals
summary: How the runtime fits together. Covers the event queue, controller loop, executor, subagent manager, and plugin wrap.
tags:
  - dev
  - internals
---

# Framework internals

Implementation-level map of the runtime, grouped into creature runtime, Terrarium engine, and Studio/API management layers.
Reader is assumed to have `src/kohakuterrarium/` open alongside this
doc. Concept docs under `../concepts/` explain *why*; this explains
*where*.

The flows below are grouped as:

1. **Agent runtime**: lifecycle, controller loop, tool pipeline,
   sub-agents, triggers, prompt aggregation, plugins, waiting for a model
   service.
2. **Persistence & memory**: session persistence, compaction.
3. **Terrarium, Studio & adapters**: graph runtime, channels, environment
   vs session, Studio management facade, API/CLI adapters, compose algebra,
   package system, MCP, machines and processes, the server, the kept browser.

A final [Cross-cutting invariants](#cross-cutting-invariants) section
collects the rules that apply system-wide.

---

## 1. Agent runtime

### 1.1 Agent lifecycle (standalone creature)

The CLI entry is `cli/run/run.py:run_agent_cli()`. It validates the config
path, picks an I/O mode (`cli` / TUI), then drives everything through
the Terrarium engine: `Terrarium(pwd=…)` plus `engine.add_creature(…)`
(or `engine.apply_recipe(…)` for a recipe), handing the engine to
`run_engine_with_rich_cli()` / `run_engine_with_tui()`. Programmatic
embedders construct the agent directly with `await Agent.build(…)`.

`Agent.__init__` (`src/kohakuterrarium/core/agent/assembly.py`) runs
bootstrap in a fixed order: `_init_llm`, `_init_registry`, `_init_executor`,
`_init_plugins`, `_init_subagents`, `_init_output`, `_init_skills`,
`_init_controller`, `_init_input`, `_init_user_commands`, `_init_triggers`. The
class is put together from one mixin per concern; `core/agent/README.md` says
what each is for.

Registry init has three phases: wire creature-declared tools,
drop any provider-native tools unsupported by the active provider, then
auto-inject the provider-native tools advertised by that provider unless the
creature opted them out.

`await agent.start()` (`core/agent/startup.py`) starts input and output
modules, wires TUI callbacks if any, starts the trigger manager, wires
completion callbacks, starts to connect the MCP servers beside itself
(`core/agent/mcp_start.py`), initializes `CompactManager`,
loads plugins, publishes session info, and starts the termination
checker.

`await agent.run_forever()` (`core/agent/turn/drive.py`) is the autonomous main
loop: it replays session events if resuming, restores triggers, fires
the startup trigger, then loops: `event = await input.get_input()` →
`_process_event(event)`. (`agent.run(content)` is not the loop;
it is the typed single-turn driver returning a `TurnResult`;
`run_stream` is its streaming sibling.) `stop()`
tears everything down in reverse order. The agent owns: `llm`,
`registry`, `executor`, `session`, `environment`, `subagent_manager`,
`output_router`, `controller`, `input`, `trigger_manager`,
`compact_manager`, `plugins`.

See [concepts/foundations/composing-an-agent.md](../concepts/foundations/composing-an-agent.md)
for the conceptual picture.

### 1.2 Controller loop and event model

Everything flows through `TriggerEvent` (`core/events.py`). Fields:
`type, content, context, timestamp, job_id?, prompt_override?, stackable`.
Types include `user_input`, `idle`, `timer`, `context_update`,
`tool_complete`, `channel_message`, `monitor`,
`error`, `startup`, `shutdown`.

Every producer hands its event to `agent.post_event(event)`, which puts it
on the agent's `EventInbox` (`core/incoming/inbox.py`) before it returns. The
loop of the agent (`core/loop/host.py`) opens a turn with the first events;
which of them a turn takes is decided in `core/agent/turn/choosing.py`, and
`core/agent/turn/mid_turn.py` writes the messages of what joins the running
turn between two requests. Stackable events merge into one user message; a
non-stackable event and an awaited `run()` get their own turn, and hold back
only later events of the same sender. A pending workspace move leaves events
that arrive after its request for the new folder.

What a client shows for an event travels on it as `event.notice`
(`EventNotice`) and is emitted when a turn takes the event. Until then the
event is part of `agent.waiting_events`, published as the `event_queue`
activity on every change. The session log has one `inbound_message` row for
each message that did not come from the user: the exact text the model read and
the notice. `session/history/inbound.py:as_shown` turns it into the row that
clients draw. The waiting list is not logged, so a replay has the order that
was seen live.

What comes next in a turn is decided by the core of the library `karyo`, which has
no clock and no task. `Loop` (`core/loop/host.py`) stands around it and has the
creature do each step; a sub-agent runs on the same loop
([`core/loop/README.md`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/core/loop/README.md)). Per
turn:

1. Choose the events, record and show them, and write their messages
   (`core/agent/turn/steps/opening.py`).
2. Ask the model (`core/agent/turn/steps/rounds.py`) and parse tool, sub-agent and
   command events as they arrive in the stream.
3. Start each call as an `asyncio` task: native calls together when the
   answer is complete, calls of a text format each when its block closes.
4. When the answer is whole and its direct calls have ended, write their
   results, in the order of the calls, and what waits in the queue.
5. Ask again while there is something to read; otherwise end the turn
   (`core/agent/turn/steps/closing.py`).

See [concepts/modules/controller.md](../concepts/modules/controller.md)
and the [stream-parser impl-note](../concepts/impl-notes/stream-parser.md).

### 1.3 Tool execution pipeline

The stream parser (`parsing/`) emits events when it detects a tool
block in the configured `tool_format`: native (default:
the LLM provider's own function-calling envelope), bracket
(`[/bash]@@command=ls\n[bash/]`), or XML (`<bash command="ls"></bash>`). Each
detected tool becomes an executor task via
`executor.submit_from_event()`.

The executor (`core/jobs/executor.py`) stores `{job_id: asyncio.Task}` and
builds a `ToolContext` for each invocation with `working_dir`,
`session`, `environment`, file guards, a file-read-state map, the job
store, and the agent name.

Three modes:

- **Direct**: awaited in the same turn, and what a tool is that names no
  `execution_mode`. Results batch into the next controller feedback event.
- **Background**: `run_in_background=true` in the call. The task keeps
  running; completion emits a future `tool_complete` event. A command
  (`moves_to_background`) first stays `Executor.start_seconds` in its turn, so
  that the model reads how it started.
- **Stateful**: a tool that stays open over several turns. Its end starts no
  turn by itself.

Invariants (enforced in `core/agent/tools/dispatch.py` and
`core/jobs/executor.py`):

- Native calls start when the answer is complete. With a text format a tool
  starts the moment its block parses, while the LLM goes on writing.
- The tools of one answer run in parallel.
- Direct calls of tools marked `is_concurrency_safe = False` run in the order of
  the answer they are in (`core/jobs/call_order.py`) while safe tools remain
  parallel. A call in the background waits for those before it and holds back none.
- Provider-native tools are advertised to the provider but never executed
  through the tool runner.
- LLM streaming is never blocked on tool execution.

See [concepts/modules/tool.md](../concepts/modules/tool.md) and
[impl-notes/stream-parser.md](../concepts/impl-notes/stream-parser.md).

### 1.4 Sub-agent dispatch

Sub-agents are spawned by `modules/subagent/manager.py:spawn`. A sub-agent
cannot spawn sub-agents, so there is no depth setting. A new `SubAgent`
(`modules/subagent/base.py`) reuses the parent's tools, LLM, and tool format,
and runs on a `Controller` and an `Executor` of its own. What happens at each
step, and when it is stopped there, is in `modules/subagent/README.md`.

The result of one in the background reaches the parent as a `tool_complete`
event, like that of a tool.

Shared iteration budgets are resolved in `SubAgentManager._resolve_child_budget`:
`budget_allocation` creates a fresh child budget, otherwise `budget_inherit`
reuses the parent's budget object when present.

See [concepts/modules/sub-agent.md](../concepts/modules/sub-agent.md).

### 1.5 Trigger system

`modules/trigger/base.py` defines `BaseTrigger`: an async generator
that yields `TriggerEvent`s. `to_resume_dict()` / `from_resume_dict()`
handle persistence.

Built-ins: `TimerTrigger`, `SchedulerTrigger`, `ChannelTrigger` and
`ContextUpdateTrigger`. The `TriggerManager`
(`core/trigger_manager.py`) keeps a dict of triggers and their
background tasks. On start, it launches one task per trigger that
calls `wait_for_trigger()` again and again and pushes events into the agent's queue. The
`CallableTriggerTool` (`modules/trigger/callable.py`) wraps each universal trigger class so agents can hot-plug
triggers at runtime.

On resume, trigger state is rebuilt from `state[agent:triggers]` in the
session store.

See [concepts/modules/trigger.md](../concepts/modules/trigger.md).

### 1.6 Prompt aggregation

`prompt/aggregator.py:aggregate_system_prompt` assembles the final
system prompt: `system.md` first, rendered with `render_template_safe`
(an undefined variable becomes an empty string), then only the framework
sections whose subject exists in this creature. The text about channels and
the team comes from `terrarium/runtime_prompt.py`, which composes it again
when the graph changes; a model that has read the prompt is told the difference.

Parts are joined with double newlines. `system.md` must never contain
the tool list, tool call syntax, or full tool docs; those are
auto-aggregated or loaded on demand with the `info` tool.

See [impl-notes/prompt-aggregation.md](../concepts/impl-notes/prompt-aggregation.md).

### 1.7 Plugin systems

One plugin class, `BasePlugin` (`modules/plugin/base.py`), loaded by
`bootstrap/plugins.py` and run by the manager in `modules/plugin/`.

**Prompt contributions** (`get_prompt_content`, `presentation_contribution`)
are collected by the manager in priority order and placed by the
aggregator at aggregate time. The tool inventory, tool guidance, skills and
group blocks are framework sections, not plugins.

**Lifecycle hooks** hook into agent events. The manager evaluates
`should_apply` / `applies_to` before every hook call, supports
plugin-contributed controller commands and plugin-contributed termination
checkers, and treats `PluginBlockError` from a `pre_*` hook as a veto.

The post-LLM path is a rewrite chain:
plugins can rewrite the final assistant text, after which the runtime emits
an `assistant_message_edited` activity event for auditability.

Packages declare plugins in `kohaku.yaml`; plugins listed in
`config.plugins[]` load when the agent starts.

See [concepts/modules/plugin.md](../concepts/modules/plugin.md).

### 1.8 Waiting for a model service

`llm/recovery/outage.py` tells the faults that pass by themselves (no
connection, an overloaded service, a rate limit with a known end) from those
that need somebody (no credit, a wrong key). After a passing one the turn does
not fail: the creature's `OutageDesk` (`core/recovery/outage.py`) holds it, waits longer
each time and asks again, and creatures of one process that wait for the same
service take turns. Sub-agents wait at the desk of their creature. Clients read
the state as the `service_outage` activity and can end the wait or ask at once.
Time limits on work stand still meanwhile (`utils/timing/work_clock.py`). How long a
provider is waited for is a setting (`llm/profiles/outage.py`).

A request that is out and has no answer yet is something else: nothing failed.
The creature's `SilenceDesk` (`core/recovery/silence.py`) tells it after 20 seconds as the
`service_silence` activity and changes nothing about it. `chat_with_recovery`
opens each request there, of the creature or of a sub-agent, and closes it with
the first word or tool call. What the service does until then comes from the
provider through `llm/stream/signs.py`: the request went out, bytes came, the
model thinks. The hooks of `sign_hooks` read the first two from the connection,
because the SDKs drop keep-alives. A provider that asks a failing service again by itself says so with
`tell_again`, which is told at once. An external creature makes no request of KT; its
`ExternalHost` (`external/host/waiting.py`) opens one at the start of a turn and after its last
running call.

---

## 2. Persistence & memory

### 2.1 Session persistence

Sessions live in a single `.kohakutr` file backed by KohakuVault
(SQLite), format version 4 (`session/store/lifecycle/version.py`). A file of an
older format is converted into a new one beside it (`session/migrations/`) and
stays as it was. Tables (`session/store/lifecycle/tables.py`): `meta`, `state`, `events`
(append-only), `channels` (message history), `subagents` (snapshots
before destruction), `jobs` and `messages` (what the model had, one row for each
change). The search index is a file of its own in `.kt-search`
(`session/search/beside.py`). Binary artifacts live beside the DB in
`<session>.artifacts/` and are managed by `llm/media/stored.py`.

Writes happen on:

- every tool call, text chunk, trigger fire, and token-usage emission
  (event log),
- every change of a conversation (a row that says what stays and what is new),
- memory change,
- channel send.

Resume (`session/resume/resume.py`): load `meta`, load the newest
conversation per agent, restore memory/state, restore triggers, replay
events to the output module (for scrollback), reattach sub-agent
conversations. Non-resumable state (open files, LLM connections, TUI,
asyncio tasks) is rebuilt from config.

`session/search/index.py` + `session/search/models/embedding.py` provide FTS5 and vector
search over the event log. Embedding providers: `model2vec`,
`sentence-transformer`, `api`. Vectors are stored alongside event blocks
for hybrid search.

See [impl-notes/session-persistence.md](../concepts/impl-notes/session-persistence.md).

### 2.2 Context compaction

`core/compact/manager.py:CompactManager` is asked after every answer and
at the end of a turn. `should_compact()` checks whether the next request
exceeds 80% of `max_context` (configurable via `compact.threshold` and
`compact.max_tokens`). A `CompactRound` (`core/compact/round.py`) emits a `compact_start` activity
event, spawns a background task that runs the summarizer LLM
(`core/compact/writing.py`: the model chosen for compaction, else or
when it fails the creature's own), and
atomically splices the summary into the conversation.
The live zone (the last `keep_recent_turns` turns) is never summarized.

An edit of a summarized message meanwhile gives the summary up, and
messages added meanwhile stay behind it. See
[impl-notes/non-blocking-compaction.md](../concepts/impl-notes/non-blocking-compaction.md)
for the full reasoning.

---

## 3. Multi-agent & serving

### 3.1 Terrarium engine

`terrarium/engine/engine.py:Terrarium` is the runtime engine, one per
process, hosting every creature. The engine owns:

- `_topology: TopologyState`: pure-data graph model
  (`terrarium/graph/topology.py`) tracking which creatures share which
  graphs, which channels exist, who listens / sends.
- `_creatures: dict[str, Creature]`: live wrappers
  (`terrarium/creature/host.py`).
- `_environments: dict[str, Environment]`: one per graph; holds
  `shared_channels`.
- `_session_stores: dict[str, SessionStore]`: one per attached graph.
- `_subscribers: list[_Subscriber]`: `EngineEvent` pub-sub.

A standalone agent is a 1-creature graph; a recipe is a connected
graph with channels. `Terrarium.with_creature(config)` is the solo
shortcut; `Terrarium.from_recipe(recipe)` walks a `TerrariumConfig`
via `terrarium/recipe/loader.py:apply_recipe` (declare channels, add direct
channels per creature, add `report_to_root` when a root is declared,
wire listen / send edges, start everything). Creatures never learn
they are in a terrarium except through their channels and (optionally)
the topology hint baked into their system prompt.

**Channel injection.** When a creature joins a graph that has channels
it listens to, `terrarium/channels/channels.py:inject_channel_trigger` adds a
`ChannelTrigger` to its `trigger_manager`. This is the one sanctioned
downward injection in the layer model: a creature in a graph does
know it has peers (it has to), but only via the handles the engine
gave it. Solo creatures get no injection.

**Hot-plug.** Topology can change at runtime. `Terrarium.connect(a, b,
channel=...)` may merge two graphs (environments union, channels
pool, attached session stores merge into one via
`terrarium/session/coord.py:apply_merge`). `Terrarium.disconnect` may
split a graph (parent session is duplicated to each side via
`apply_split`). The pure-data topology mutators in
`terrarium/graph/topology.py` return a `TopologyDelta` whose
`kind in {"nothing", "merge", "split"}` drives the live updates.

**Session merge / split.** The unit of session is the connected
component of the graph. Topology changes that don't affect graph
membership reuse the existing store. `terrarium/session/coord.py`
implements both branches and emits `TOPOLOGY_CHANGED`
events.

**Event bus.** `terrarium/events.py:EngineEvent` tells what happens to the
structure: topology and wiring changes, creature lifecycle, channel messages,
Drives, and whether a creature is in a turn. Text, tool activity and errors of
one creature come through `Creature.run_stream` / `Creature.attach` instead. `Terrarium.subscribe(filter)` returns an
async iterator over events matching `EventFilter`. Each subscriber
gets its own queue; cancelling the iterator de-registers.

The HTTP route path uses `api/deps.py:get_service()` and the
Studio route/session modules.

See [concepts/multi-agent/terrarium.md](../concepts/multi-agent/terrarium.md)
and [concepts/multi-agent/privileged-node.md](../concepts/multi-agent/privileged-node.md).

### 3.2 Channels

`core/channel.py` defines two primitives:

- `SubAgentChannel`: queue-backed, one consumer per message, FIFO.
  Supports `send` / `receive` / `try_receive`.
- `AgentChannel`: broadcast. Each subscriber holds its own queue via
  `ChannelSubscription`. Late subscribers miss old messages.
  A creature subscribes in the moment it is wired to listen, also when it
  starts later; it then reads what was sent meanwhile.

Channels live in a `ChannelRegistry` under `environment.shared_channels`
(terrarium-wide) or `session.channels` (per-creature private). Auto-
created channels: one broadcast channel per creature and `report_to_root`.
`ChannelTrigger` binds a channel to an agent's event stream, turning
incoming messages into `channel_message` events.

See [concepts/modules/channel.md](../concepts/modules/channel.md).

### 3.3 Environment vs Session

- `Environment` (`core/environment.py`) holds terrarium-wide state:
  `shared_channels`, optional shared context dict, session bookkeeping.
- `Session` (`core/session.py`) holds per-creature state: private
  channel registry (or aliased to environment's), `scratchpad`, `tui`
  ref, `extra` dict.

One session per agent instance. In terrariums, environment is shared
across all creatures; sessions are private. Creatures never touch
each other's sessions; shared state goes strictly through
`environment.shared_channels`.

See [concepts/modules/session-and-environment.md](../concepts/modules/session-and-environment.md).

### 3.4 Studio and adapter layer

`studio/` is the management facade above the Terrarium engine. It owns
catalog, identity/settings, active sessions, saved-session persistence, attach
policies, and editor workflows. `api/` routes and CLI commands should delegate
those policies to Studio namespaces rather than duplicating them.

`api/deps.py:get_service()` gives route handlers the `TerrariumService` of
the account a request comes from; its engine is there for what needs the runtime
graph of this computer. Session chat/control routes use
Studio session modules and engine-backed `Creature.chat()` semantics.

`serving/` holds launch helpers (`web.py`, `desktop/`); `hosting/` holds the
tunnels (`tunnel/`) and the process-wide metrics aggregator (`process_metrics.py`).

### 3.5 Compose algebra internals

`compose/core.py` defines `BaseRunnable.run(input)` and
`__call__(input)`. Operator overloads wrap the composition:

- `__rshift__` (`>>`) → `Sequence`; a dict-valued `>>` becomes a
  `Router`.
- `__and__` (`&`) → `Product` (run in parallel).
- `__or__` (`|`) → `Fallback`.
- `__mul__` (`*`) → `Retry`.

Plain callables are auto-wrapped in `Pure`. `agent()` constructs a
persistent `AgentRunnable` (shares conversation across calls);
`factory()` constructs an `AgentFactory` that creates a fresh agent
per call; `step()` borrows a creature of a running engine. All three
drive one `Creature.run_stream` turn per question. `iterate(x)` runs the
pipeline again and again, each output being the next input.

A context variable says whether a value came from the caller: only then may
a creature read it as a slash command. A second one holds the runs being
recorded, so that every function and creature step enters itself.

See [concepts/python-native/composition-algebra.md](../concepts/python-native/composition-algebra.md).

### 3.6 Package / extension system

Install: `packages/install.py:install_package(source, editable=False)`. Three
modes: git clone, local copy, or `.link` pointer for editable.
Landing dir: `~/.kohakuterrarium/packages/<name>/`.

Resolution: `packages/resolve.py:resolve_package_path("@<pkg>/<sub>")` follows `.link`
pointers or walks the directory. Used by config loaders (e.g.,
`base_config: "@pkg/creatures/…"`) and CLI commands.

A `kohaku.yaml` manifest declares the package's `creatures`,
`terrariums`, `tools`, `plugins`, `io`, `triggers`, `skills`,
`commands`, `user_commands`, `prompts` / `templates`,
`framework_hints`, `llm_presets`, and `python_dependencies`.

Terminology:

- **Extension**: a Python module contributed by a package
  (tool / plugin / LLM preset).
- **Plugin**: a lifecycle-hook implementation.
- **Package**: the installable unit that may contain any of the
  above plus configs.

### 3.7 MCP integration

`mcp/client.py:MCPClientManager.connect(cfg)` opens a stdio or
HTTP MCP session, calls `session.initialize()`, discovers tools via
`list_tools`, and caches results into `self._servers[name]`.
`disconnect(name)` cleans up.

Each configured server that has connected registers the meta-tools and
refreshes the prompt section; the first turn waits for the servers
(`McpStart.wait`). By default (`mcp_tool_listing:
compact`) it builds a bounded "Available MCP Tools" block with each
connected server's name, first instructions line, and discovery
guidance; `full` lists every server, tool and parameter.
Runtime `mcp_connect` / `mcp_disconnect` refresh the same block. Agents
invoke MCP tools through the builtin `mcp_call(server, tool, args)`
meta-tool, plus `mcp_list` / `mcp_connect` / `mcp_disconnect`.
`mcp_list_resources(server)` and `mcp_read_resource(server, uri)` fetch
resources on demand over the same session.

Transports: `stdio` (subprocess with stdin/stdout) and `streamable_http`, `http` / `sse`.

### 3.8 Machines and processes

A `HostNode` (`machines/node/host.py`) is the engine of one account, or of a
server without accounts, and what serves its workers. By default that engine
runs in a process of its own beside the web server (`machines/node/apart/`),
which starts it again when it dies; both talk over the same line as a host and
a worker on another computer.

Whoever wants something of a creature asks the `TerrariumService`
(`terrarium/service/`), which finds the machine it lives on. What runs there is
an operation of `studio/node/`, registered by name with `@node_op`. A worker
records its own sessions and the host keeps a copy of each
(`session/sync/`, `session/mirror/`), so that it can be read and resumed while the worker is
away.

See [concepts/laboratory.md](../concepts/laboratory.md).

### 3.9 The server

`api/lifespan.py` starts and stops the parts of a server in one order for every
mode. `api/account_mode.py` holds what depends on accounts, and turns them on
or off while the server runs. A module of `api/routes/` declares a `Router` of
`api/routing.py`: FastAPI analyses its routes at their first request, so that
several hundred of them do not slow the start.

Every console command begins in `doors.py`, which needs only the standard
library: an install that is not whole is told in sentences.

### 3.10 The kept browser

The logins of an account live in one browser (`browser/kept/`) that the
sessions of its creatures share. Each session gets a lease and sees only its
own tabs. The browser ends with its last session; a session with network rules
of its own gets a browser of its own.

See `browser/README.md`.

---

## Cross-cutting invariants

These apply across the flows above. Violating any of them breaks
something.

- **One turn per agent.** Only one LLM turn runs at a time. Enforced by the loop (`core/loop/host.py`).
- **Parallel tool dispatch.** The tools of one answer run beside each
  other, except the unsafe ones of the next point. Starting them one after
  another is a bug.
- **Order of unsafe tools.** Direct calls of tools marked not concurrency-safe
  keep the order of their answer; otherwise an edit races the test run after it.
- **Provider-native tool bypass.** Provider-native tools must never reach
  executor execution.
- **Non-blocking compaction.** The conversation swap is atomic and
  only happens between turns. The controller never sees messages
  vanish mid-LLM-call.
- **Event stackability.** A burst of identical stackable events
  coalesces into one user message; non-stackable events always break a
  batch.
- **No event is dropped.** The inbox of an agent has no limit; what waits is
  shown in `agent.waiting_events`.
- **Terrarium session isolation.** Creatures never touch each other's
  sessions. Shared state goes through `environment.shared_channels`,
  period.
- **A thread reads copies.** Lists of sessions are made in threads, while the
  event loop adds and removes creatures, jobs, channels and machines. Such a
  thread loops over a copy that is made in one step
  (`list(self._jobs.values())`), and asks with `.get` for what may be gone.
- **A creature is built from what is known.** Building runs on the event loop in
  one step. Its modules and files are looked up in a thread before it
  (`bootstrap/ahead.py`), because each access may be a round trip to a network share.
  A session that is open knows whose it is; the key of its seals and the secrets that
  the user gave are asked for at each step of it, never kept.

If you change any flow, re-check these.
