---
title: Glossary
summary: Plain-English definitions for the vocabulary used across the docs.
tags:
  - concepts
  - glossary
  - reference
---

# Glossary

Plain-English definitions for the vocabulary KohakuTerrarium uses. If
you land in the middle of a doc and a word stops you, this page is the
lookup. Each entry points to the full concept doc.

## Creature

A self-contained agent. The first-class abstraction in KohakuTerrarium.
A creature has a controller, tools, triggers, (usually) sub-agents,
input, output, a session, and optional plugins. It runs standalone or
inside a terrarium. Full: [what is an agent](foundations/what-is-an-agent.md).

## Controller

The reasoning loop inside a creature. Pulls events off a queue, asks
the LLM to respond, dispatches tool and sub-agent calls that come
back, feeds their results in as new events, decides whether to loop.
The LLM is the brain; the controller is the loop
that makes it act over time. Full: [controller](modules/controller.md).

## Input

How the outside world hands a user's message to the creature. In
practice, just one specific kind of trigger: the one labelled
`user_input`. Built-ins include CLI, TUI, and `none` (trigger-only
creatures); audio/ASR is provided as opt-in custom modules. Full:
[input](modules/input.md).

## Trigger

Anything that wakes the controller without explicit user input.
Timers, idle detectors, webhooks, channel listeners, monitor
conditions. Each trigger pushes `TriggerEvent`s onto the creature's
event queue. Full: [trigger](modules/trigger.md).

## Output

How a creature talks back to its world. A router receives everything
the controller emits (text chunks, tool activity, token usage) and
fans it out to one or more sinks: stdout, TTS, Discord, file. Full:
[output](modules/output.md).

## Tool

A named capability the LLM can call with arguments. Shell commands,
file edits, web searches. A tool can also be a message bus, a state
handle, or a nested agent; the framework does not police what
happens behind the call. Full: [tool](modules/tool.md).

## Sub-agent

A nested creature spawned by a parent for a bounded task. Has its own
context and (usually) a subset of the parent's tools. Conceptually
also a tool: from the LLM's side, calling a sub-agent looks like
calling any tool. Full: [sub-agent](modules/sub-agent.md).

## TriggerEvent

The single envelope all external signals arrive in. User input, timer
fires, tool completions, channel messages, sub-agent outputs: all
become `TriggerEvent(type=..., content=..., ...)`. One envelope means
one code path. Full: [composing an agent](foundations/composing-an-agent.md).

## Channel

A named broadcast pipe. Every subscriber receives every message sent
on it; there is no queue/consume semantics at the [graph](#graph)
layer. Channels live either in a creature's private session or in a
graph's shared environment. A `send_channel` tool plus a
`ChannelTrigger` is how cross-creature communication works. Full:
[channel](modules/channel.md).

## Output wiring

Configurable framework-level routing of a creature's turn-end output.
Declared via `output_wiring:` in the creature config; at the end of
every turn, the framework emits a `creature_output` `TriggerEvent`
into each listed target creature's event queue. No `send_channel`
call required, no channel involved: it rides the same event path as
any other trigger. Use for deterministic pipeline edges; keep
channels for conditional / broadcast / observation traffic. Full:
[output wiring in the terrariums guide](../guides/terrariums.md#output-wiring).

## creature_output (event type)

The `TriggerEvent` type the framework emits for each `output_wiring`
entry at turn-end. Context carries `source`, `target`, `with_content`,
`source_event_type`, and a per-source-creature `turn_index`, plus a `note`
when the source did not finish its turn or said nothing. Plugins
on the receiving creature see it through the normal `on_event` hook.

## Session

Per-creature **private** state: its memory, private channels, TUI
reference, a store of running jobs. Serialised to `.kohakutr` files.
One session per creature instance. Full:
[session and environment](modules/session-and-environment.md).

## Environment

**Shared** state across a terrarium: the shared channel registry plus
an optional shared context dict. Creatures get private-by-default,
shared-by-opt-in behaviour: they only see shared channels they
explicitly listen on. Full:
[session and environment](modules/session-and-environment.md).

## Memory

The notes of a creature: short named texts it writes with the `memory`
tool. When older messages are summarized, the notes stay as they were written:
about 2,000 tokens of them stand behind the summary word for word, the others by
their beginning, or by name and first line, to be read when needed. You see and change them in the Memory panel or
with `/memory`. They belong to one session; a *team* note is
shared by all creatures of a graph, and a *kept* note is also there in
later sessions, usually those in the same project folder. Full:
[history and compaction](modules/history-and-compaction.md#the-creatures-memory).

## Slip

Text for the model that stands beside a message and that the
conversation shown to you does not contain. KT uses slips to tell a
creature that you changed a note, that several messages of yours were
sent separately, which work "Send now" cut off, or that you now write
from a chat app; plugins add them with
`PluginContext.add_slip()`.

## Plugin

Code that modifies the *connections between modules* instead of
forking a module. One `BasePlugin` class that hooks `pre_llm_call`,
`post_tool_execute`, and so on, and may contribute prose to the system
prompt. A `pre_*` hook can raise
`PluginBlockError` to abort an operation. Full: [plugin](modules/plugin.md).

## Skill mode

Config knob (`tool_doc_mode: brief | standard | full`) that decides whether the
system prompt ships full tool documentation up front (`full`,
bigger) or names and one-liners, with short guidance (`standard`) or without
(`brief`), that the agent expands on demand with `info`. Pure trade-off; nothing else
changes. Full: [prompt aggregation](impl-notes/prompt-aggregation.md).

## Framework commands

Inline directives the LLM can emit mid-turn to talk to the framework
without a full tool round-trip. They use the **same syntax family as
tool calls**: whatever `tool_format` the creature is configured with
(bracket, XML, or native). The word "command" here is about the
*intent* (talking to the framework rather than running a tool), not
about a different syntax.

With `tool_format: bracket` (a `native` creature uses the tools `info` and `skill`):

- `[/info]tool_or_subagent_name[info/]`: load full documentation for a tool or sub-agent on demand.
- `[/read_job]job_id[read_job/]`: read output from a running or completed background job (supports `--lines N` and `--offset M` flags in the body).
- `[/jobs][jobs/]`: list currently running background jobs (with their IDs).
- `[/wait]job_id[wait/]`: block the current turn until a background job finishes.

Command names share a namespace with tool names; the "read job
output" command is deliberately called `read_job` so it does not
collide with the `read` file-reader tool.

## Studio

The management layer above the [terrarium](#terrarium) engine. A
Python class (`kohakuterrarium.Studio`) that exposes six namespaces
(`catalog`, `identity`, `sessions`, `persistence`, `editors`, `attach`)
for the concerns every UI and automation otherwise re-implements:
package discovery, LLM profiles and API keys, active session
lifecycle, saved-session resume / fork / export, workspace
creature / module CRUD, and attach-policy advertisement. The web
dashboard, desktop app, `kt` CLI, and your own Python code all
delegate to Studio, each as an adapter over it. Full:
[studio](studio.md). The page called **Studio** is where you
[raise and change creatures of your own](../guides/raising-creatures.md).

## Terrarium

The runtime engine that hosts every running creature in the process.
A standalone agent is a 1-creature [graph](#graph) inside the engine;
a multi-creature team is a connected graph wired by channels. The
engine owns creature CRUD, channel CRUD, output wiring, [hot-plug](#hot-plug),
and the topology + session bookkeeping that follows graph changes
([auto-split / auto-merge](#auto-split--auto-merge)). It does *not*
run an LLM and does not have its own reasoning loop; that lives in
creatures. What it does decide is structural: which creatures share a
connected component, which session store backs which graph, where
each turn-end output gets delivered. Creatures don't know they are
in a terrarium; the same config still runs standalone. Full:
[terrarium](multi-agent/terrarium.md).

## Recipe

The YAML config file that populates a fresh [terrarium](#terrarium)
engine with a specific multi-creature setup. The engine itself is
always present; a recipe is a sequence of "add these creatures,
declare these channels, wire these edges, optionally promote one to
[root](#root)." A saved session keeps its own
graph and configs: resuming it does not read the recipe again, so edits
of a recipe reach new sessions only.

## Graph

A connected component inside the [terrarium](#terrarium) engine: a
set of creatures that share at least one channel path. Two unrelated
creatures live in two graphs; drawing a channel between them merges
the graphs (and unions their session histories). Removing the last
channel between two halves splits a graph (and copies the history
into each side). The graph is the unit of session: creatures in the
same graph see the same `.kohakutr` file. Full:
[terrarium](multi-agent/terrarium.md).

## Root

The recipe keyword (`root:` in a `terrarium.yaml`) that designates
which node in the graph is the [privileged node](#privileged-node)
representing the user. The recipe loader marks it privileged, opens a
`report_to_root` channel that every other creature is wired to send
on, makes it listen on every other channel, and mounts it as the
user-facing surface (TUI / CLI / web). "Root" is a config convention,
not a separate runtime type; at runtime it is a privileged node with
the standard user-facing wiring. Full:
[privileged node](multi-agent/privileged-node.md).

## Privileged node

A creature that may change its whole [graph](#graph) with the
[group tools](#group-tools): every creature that is not privileged itself,
and every channel. An ordinary creature changes only the team below it, the
creatures it spawned and the ones they spawned. A creature the user adds is
privileged; one another creature spawns is not and has a limited spawn
budget; in a recipe the [`root:`](#root) node and members marked
`privileged: true` are. Privilege is a property of the runtime creature
handle, not the underlying agent config; the same config can run privileged
in one terrarium and unprivileged in another. Full:
[privileged node](multi-agent/privileged-node.md).

## Group tools

The built-in tools that inspect or change a [graph](#graph) from inside it:
`group_status`, `group_send`, `group_add_node`, `group_remove_node`,
`group_control_node`, `group_channel`, `group_wire`. Every
creature has them and uses them on its own team; a
[privileged node](#privileged-node) uses them on the whole graph. A creature
that may have nobody below it has no `group_add_node`. Every change emits an
`EngineEvent` so observers and runtime prompts stay in sync. Full:
[builtins reference](../reference/builtins.md).

## Hot-plug

Adding or removing a creature, channel, or wiring edge in a running
[terrarium](#terrarium) without restart. The engine handles the
bookkeeping: trigger injection and persistence attachment for new
pieces; trigger teardown and any [auto-split](#auto-split--auto-merge)
for removed pieces. Available imperatively
(`Terrarium.add_creature`, `connect`, `disconnect`) and via
[group tools](#group-tools) called by a creature.

## Bud

A creature that came out of another one in the same [graph](#graph). It has the
other's conversation up to that moment, its settings and its notes, and goes on
by itself. Full: [One creature becomes two](../guides/become-two.md).

## Drive

A goal with an owner, a state and a history, kept beside the session. The engine wakes its creature until it is
reached, blocked or paused. `/goal` makes one. Full: [goals](../guides/goal.md) and
[Drive](multi-agent/drive.md).

## Gems

A creature that looks after your whole KT: it wakes by itself every day, sees every project and session, starts work,
keeps a diary, and reaches you on the page, the phone or in a chat app. Full: [Gems](../guides/gems.md).

## Symbiont

An agent from outside KT, such as Claude Code or Codex, that takes a seat in a session or manages KT, from its own
window. Full: [Symbionts](../guides/symbionts.md).

## Pearl

Something a creature made that lasts: a page that runs, a document, code or a picture on the canvas, with its
versions. Full: [Canvas](../guides/canvas.md).

## Place

Where the tools of a creature work when that is somewhere else than its KT: a server over SSH, a container, or a
computer that calls in. The creature itself stays. Full:
[Working on a server or in a container](../guides/work-elsewhere.md).

## Auto-split / auto-merge

The engine's response to topology changes that affect connectivity.
When a `connect` crosses two graphs, the engine merges them: it unions
their environments and copies both session stores into a single merged
store with `parent_session_ids` tracking lineage. When a `disconnect`
or a creature / channel removal severs the only path between two
halves, the engine splits the graph: it allocates a fresh environment
per side, re-injects channel triggers against the new env, and
duplicates the session store into each side. All bookkeeping is
automatic; observers see new graph ids appear in `EngineEvent`
notifications.

## Package

An installable directory containing creatures, terrariums, custom
tools, plugins, LLM presets, and Python dependencies, described by a
`kohaku.yaml` manifest. Installed under `~/.kohakuterrarium/packages/`
via `kt install`. Referenced in configs and on the CLI with
`@<pkg>/<path>` syntax. Full: [packages guide](../guides/packages.md).

## kt-biome

The official out-of-the-box pack of useful creatures, terrariums, and
plugins, kept apart from KT and installed as a package:
to use as it is, or to build on. See
[github.com/Kohaku-Lab/kt-biome](https://github.com/Kohaku-Lab/kt-biome).

## Compose algebra

A small set of operators (`>>` sequence, `&` parallel, `|` fallback,
`*N` retry, `.iterate` async loop) for stitching agents into
pipelines in Python. Ergonomic sugar on top of the fact that agents
are first-class async Python values. Full:
[composition algebra](python-native/composition-algebra.md).

## MCP

Model Context Protocol, an external protocol for exposing tools to
LLMs. KohakuTerrarium connects to MCP servers over stdio, streamable HTTP, or legacy HTTP/SSE,
discovers their tools, and surfaces them to the LLM through meta-tools
(`mcp_call`, `mcp_list`, …). Full: [mcp guide](../guides/mcp.md).

## Compaction

The background process that summarises old conversation turns when the
context is getting full. Non-blocking: the controller keeps running
while the summariser works, and the swap happens atomically, without waiting
for the turn to end. Full: [non-blocking compaction](impl-notes/non-blocking-compaction.md).

## Laboratory (Lab)

The network layer between Studio and Terrarium that lets one host
coordinate creatures on remote workers. WebSocket-based, with a custom
binary envelope so file blobs and session events ride raw. Studio
and Terrarium are designed to not notice the Lab is there. Full:
[laboratory](laboratory.md).

## Host

The process running `kt serve start --mode lab-host`. Owns Studio + the
HostEngine (the Lab's server side). Accepts worker connections, and runs
creatures itself: it is the node `_host`. Every other server is a host too,
without an address for workers.

## Worker

A process running `kt lab-client`. Hosts creatures and exposes them
to the host over Lab adapters. Has its own filesystem, its own
config directory, and ideally its own credentials store.

## Node

A host or a worker; any process speaking the Lab protocol.
Addressed by `node_id` (`_host` for the host, the client's
`--name` for a worker).

## Adapter

A class registered on a node that handles one or more APP
namespaces. The worker side of every Lab feature is an adapter:
`TerrariumRuntimeAdapter` (engine ops), `TerrariumSessionAdapter`
(history + resume), `TerrariumFilesAdapter` (file IO),
`StudioIdentityAdapter` (per-node credentials), …

## Cluster

A set of cross-node-connected graphs that form one logical
multi-creature graph. Tracked in
`MultiNodeTerrariumService._cluster_links`. Listings, history,
chat, and resume all fold the cluster into a single session from
the user's perspective.

## Mirror

The host-side replica of a worker's session file. Populated by the
`SessionEventTee` on the worker pushing meta + events over the
`terrarium.session.sync` APP namespace, written by the host's
`SessionMirrorWriter`. Every Studio read API serves from the mirror.

## See also

- [Concepts index](README.md): the full section map.
- [What is an agent](foundations/what-is-an-agent.md): the deeper story that introduces most of these words together.
- [Boundaries](boundaries.md): when to treat any of the above as optional.
