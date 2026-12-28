---
title: Graph and sessions
summary: How the terrarium computes connected components, mutates topology under mutation calls, and keeps the session store consistent across merges and splits.
tags:
  - concepts
  - impl-notes
  - graph
  - persistence
---

# Graph and sessions

## The problem this solves

A multi-creature terrarium is a graph that can change at runtime.
Three properties have to hold simultaneously:

1. **Reactive topology.** The runtime mental model (what shares an
   environment, what shares a session) has to follow connectivity
   automatically. If the user removes the last channel between two
   halves, those halves should become independent without operator
   intervention.
2. **Lossless history.** Merges and splits are informational
   transitions; a creature's prior conversation should still be
   recoverable from any descendant of the original graph.
3. **Live channels never reroute under their own messages.** When the
   environment changes (because of a merge or split), in-flight
   channel triggers must continue to deliver against the right live
   registry. Subscribers do not get notified to re-subscribe; the
   engine has to keep them pointed at the surviving objects.

A naïve approach (recompute graphs from scratch on every read, or
freeze the topology at start) breaks one of those three.

## Options considered

- **Eager full reindex on every mutation.** Recompute the whole graph
  table every time. Simple. O(N) per mutation, expensive observability
  (every change implies a full diff), and forces anyone who held a
  graph id to invalidate it.
- **Lazy: don't track components; ask "are A and B connected?" on
  demand.** Cheap mutations, expensive shared-environment lookup,
  hard to attach a session store to "a graph" if the graph doesn't
  exist as an object.
- **Pre-mutation prediction.** Compute the post-mutation components
  before applying the change, and reject changes that would create
  surprising states. Too restrictive; topology changes are user
  actions, not requests for permission.
- **Apply, then normalise.** Mutate the topology. After every change,
  recompute components only inside the affected graph and emit a
  `TopologyDelta` describing what happened. The engine reacts to the
  delta: re-allocate environments, copy session stores, repoint
  creatures, re-inject triggers, emit events. What we do.

## What we actually do

### Pure-data graph (`terrarium/graph/topology.py`)

Topology lives in a plain `TopologyState` value:

- `state.graphs: dict[graph_id, GraphTopology]`: one entry per
  connected component. Each `GraphTopology` carries its creature
  ids, channel declarations, and bipartite listen / send edge maps.
- `state.creature_to_graph: dict[creature_id, graph_id]`: reverse
  index for "which graph does this creature live in?"

Mutations are pure functions: `add_creature`, `remove_creature`,
`add_channel`, `remove_channel`, `connect`, `disconnect`,
`set_listen`, `set_send`. Each returns a `TopologyDelta` describing
what changed (`kind` ∈ {`nothing`, `merge`, `split`}, plus
`old_graph_ids`, `new_graph_ids`, `affected_creatures`). No live
agents, no asyncio: the whole module is testable as plain data.

### Connected components (`find_components`, `_normalize_components`)

Connectivity is computed by BFS over a bipartite graph: creatures on
one side, channels on the other. Two creatures are in the same
component iff there is a path through channels they share (listen or
send). `find_components` rebuilds the per-creature ↔ per-channel
adjacency maps and runs BFS from each unvisited creature.

`_normalize_components` runs after a mutation that may have severed
connectivity. If the recomputed component count is `<= 1` the delta
is `kind="nothing"`. If it is greater, the largest component keeps
the original graph id and the rest get fresh ids; channels are
redistributed by which component they actually touch; the delta
reports `kind="split"` with the affected creatures.

### Merge bookkeeping (`channels.connect_creatures`, `_merge_environment_into`, `session_coord.apply_merge`)

When `Terrarium.connect(a, b, channel=...)` calls into the topology
layer and the result is `kind="merge"`, the engine:

1. Determines the surviving graph id and the dropped graph ids.
2. `_merge_environment_into(engine, surviving, dropped)` moves every
   channel object from the dropped environments into the surviving
   environment's `ChannelRegistry`. Every existing listen trigger is
   re-injected against the new env so its `on_send` callback keeps
   pointing at the right registry and the right session store.
3. Repoints every affected creature's `graph_id` to the surviving
   graph (so subsequent topology lookups land in the right place).
4. `session_coord.apply_merge(engine, delta)` consolidates the
   session stores. It calls `merge_session_stores(old_stores,
   new_path)` which creates a new store at the surviving graph's
   path, copies every event from each old store into the new store
   via `EventCopy` (preserving `turn_index`, `spawned_in_turn`,
   `branch_id` and re-stamping event ids), and writes
   `parent_session_ids: [old_a, old_b]` plus `merged_at: <timestamp>`
   into the new store's meta.
5. Emits `TOPOLOGY_CHANGED(kind="merge", ...)`.

The new merged store immediately backs every channel persistence
callback in the surviving environment: the callback looks the store of its
graph up at each message.

When stores share an initial event sequence for an agent, `EventCopy`
skips that shared prefix and appends only the remaining source events. It
compares complete payloads, including timestamps and branch metadata, while
ignoring reassigned event IDs. This prevents an older saved prefix from
appearing again after newer replies when graphs reunite. Repeated text with
a different timestamp or branch remains a separate event. Split and merge
stores also retain the source format-version marker.

`EventCopy` returns the new id of every copied event per agent
(`event_ids.EventIdMap`), and everything that names events by id is
translated with it: compaction ranges (`replaced_from_event_id` /
`replaced_to_event_id`), summarised results, assistant round anchors,
how far each step of a conversation knows the log and its context cutoff, and the
metadata of saved messages. `record_copy.RecordCopy` then copies what a store keeps
beside its events: agent, plugin and run state, conversations step by step,
channel messages, sub-agent runs, jobs, turn rollups and artifact files.
A creature's rows come from the store it was live in; rows of a creature
that is not live there only fill gaps. New kinds of records need no entry
here: every `state` key, every row of a further table in
`session/store/lifecycle/tables.TABLE_NAMES` and every file in the artifact folder is
copied. A key with a record key as one of its `:` parts belongs to that
creature; any other key or file path fills a gap, so it has to be unique
across sessions. Only `meta`, which describes the session itself, is copied by
name. `handoff.hand_off_agent` moves the
running agent: its open round, compaction, sub-agent runs and attached
agents continue in the new store under the new ids.

### Copying ahead of the change (`terrarium/session/session_copy.py`)

A session can be tens of megabytes, so `topology_change` copies it on the
destination store's own thread before the graph changes:

1. The change runs on a copy of the topology. Only a merge or a split goes on,
   and only one at a time per engine; the next one plans again after it.
2. `SessionCopy.warm` copies in pieces of at most 256 rows. Creatures keep
   recording into the source meanwhile, and later passes pick that up. A new
   file is built as `<graph_id>.kohakutr.copy.partial`, which no session listing
   matches, and gets its name once the copy is complete.
3. The merge or split steps above then run in one event-loop step.
   `SessionCopy.finish` adds the last rows and the agents move to the new
   store in that step, so nothing can be recorded in between. The change is
   computed again here; a copy that does not match it is deleted and the
   step copies on its own.
4. The replaced stores close on a thread afterwards.

Until step 3 the sources stay the only authority. A cancelled or failed copy
and a shutdown leave the graph as it was. A crash during step 2 leaves the
sources plus a `.copy.partial` file; a crash after the rename leaves the sources
plus a full copy without a session identity. The first session an engine opens
clears its session directory of `.copy.partial` files whose writer lock is free. A merge into the kept graph's
own file adds the other session's rows to it early; a repeated merge
recognises them instead of adding them again.

Creatures of the two graphs may be recorded under the same name. Before the
stores are combined, all but one of them get their `creature_id` as record
name, and their events and state are copied under it. Rows left by a creature
that is no longer there get a name of their own when they would mix with
another history. The names are chosen
before the copy ahead starts and stay reserved until the merge is applied: a
creature that joins either graph meanwhile gets a key that is free in both.

### Names (`terrarium/creature/naming.py`)

A creature has a stable *record key* (`agent.config.name`) and a displayed
`name`. Session rows, channel subscriber ids and trigger ids use the record
key; output wiring made by name resolves to the creature. Renaming a live
creature changes only the displayed name, which the graph manifest saves as
`display_name`. The record key and earlier names keep addressing the creature
until another creature of the graph is called that.

A creature that is added under a name the session already has records of gets a record
key made from its id. What outlives the session or means the creature itself uses the name
it was created with (`created_name` in `core/shown_name.py`): the folder of
`memory: {folder: creature}`, `context.agent_name` of plugins and `{{ agent_name }}` in a
prompt. A rename changes neither.

### Split bookkeeping (`channel_lifecycle.apply_split_bookkeeping`, `session_coord.apply_split`)

When a remove or disconnect call returns a delta with `kind="split"`,
the engine:

1. Allocates a fresh `Environment` per new component. Registers each
   new component's topology channels in its environment.
2. For every affected creature: repoints `creature.graph_id` to its
   new component, rebinds the creature's agent and executor to the
   new env, and tears down + re-injects every channel listen trigger
   against the new env's channel objects.
3. `session_coord.apply_split(engine, delta)` calls
   `split_session_store(old_store, new_paths)` which creates one new
   store per new component path and `EventCopy` each child
   store with the full pre-split history. Each child store records
   `parent_session_ids: [old_graph_id]` and `split_at: <timestamp>`
   in its meta. The session store reverse map is updated so each new
   graph id resolves to its own store.
4. Emits `TOPOLOGY_CHANGED(kind="split", ...)`.

Pre-split history is preserved on every side. Branches diverge from a
shared root.

### Channel persistence callbacks (`channels._ensure_channel_persistence`)

When a channel is registered in a graph's environment that has a
session store attached, an `on_send` callback is installed on the
channel. The callback writes every send to the store via
`store.save_channel_message()`. The callback is idempotent (replacing
itself if installed again) and reads the current `_terrarium_graph_id`
on the channel object on every call, so when the channel object
moves home during a merge, the callback automatically targets the
surviving store without needing to be reinstalled.

This is what lets the merge path (step 2 above) move channel objects
without losing message persistence.

### Trigger re-injection (`channels.inject_channel_trigger`, `_teardown_existing_trigger`)

`ChannelTrigger`s are async tasks subscribed to a specific channel
object. After a merge or split, the channel objects backing a
creature's listen edges may have changed identity (a different
`ChannelRegistry`, a different `Environment`). `inject_channel_trigger`
is idempotent: it tears down any existing trigger by id
(`channel_{subscriber_id}_{channel_name}`), unsubscribes from the old
channel, and resubscribes against the new live one. The
`apply_split_bookkeeping` and `_merge_environment_into` paths call
this for every affected creature × channel pair.

### The live graph manifest (`terrarium/graph/manifest.py`, `terrarium/resume/`)

`meta["live_graph_manifest"]` describes the graph: every creature with its
packed `AgentConfig`, folder, rights and creator, the channels, listen and send
edges, output wires, and the lineage. It is written after a recipe has been
applied and again after every change of the graph.

`resume_into_engine` reads it first and rebuilds exactly that graph;
`session.resume.async_flow.inject_saved_state_async` then puts the
conversation, memory and triggers back into each creature. The recipe file is
not read. A manifest that cannot be read is an error, never a reason to fall
back to the recipe, which would bring removed creatures back.

A session without a manifest is rebuilt from `meta.config_path` or from the
config snapshot in its metadata, and gets its manifest then. A recipe on another
computer that the user has not allowed is not read: the manifest is made from the
records, and its creatures get their configs once it is allowed
(`terrarium/resume/lost_manifest.py`).

## Invariants preserved

- **Connectivity ↔ graph id.** Two creatures are in the same graph if
  and only if a channel, a parent link or a common session member group
  connects them. Always.
- **One graph, one store.** A graph id maps to at most one
  `SessionStore`. Cross-graph creatures never share a store.
- **History is preserved on transition.** Merge unions histories into
  one new store; split duplicates the source store into each new
  store. No event is dropped, no event becomes unreadable.
- **Lineage is recorded.** Every transition writes `parent_session_ids`
  and a `merged_at` / `split_at` timestamp into the new store's meta. So do
  the owners, the seals and the names of who left (`terrarium/session/facts/`).
  Each fact stands alone: one that cannot be written keeps none back, and a
  line in the conversation says which is missing.
- **Trigger objects always point at the live channel.** After any
  merge or split, every channel listen trigger has been torn down
  and re-injected against the surviving environment.
- **The session is canonical for shape.** Topology and configs on resume
  come from its manifest, not from the recipe.

## Where it lives in the code

- `src/kohakuterrarium/terrarium/graph/topology.py`: `TopologyState`,
  `GraphTopology`, `TopologyDelta`, pure mutation functions,
  `find_components`, `_normalize_components`, `_merge_graphs`.
- `src/kohakuterrarium/terrarium/engine/engine.py`: `Terrarium`
  orchestrator. `add_creature`, `remove_creature`, `connect`,
  `disconnect`, `add_channel`, `remove_channel`, plus the
  environment / session-store registries.
- `src/kohakuterrarium/terrarium/channels/channels.py`: `connect_creatures`,
  `_merge_environment_into`, `_ensure_channel_persistence`,
  `inject_channel_trigger`, `_teardown_existing_trigger`.
- `src/kohakuterrarium/terrarium/channels/lifecycle.py`:
  `apply_split_bookkeeping`, channel removal flow, environment
  reallocation.
- `src/kohakuterrarium/terrarium/session/coord.py`: `apply_merge`,
  `apply_split`, `merge_session_stores`, `split_session_store`,
  meta refresh helpers.
- `src/kohakuterrarium/terrarium/session/`: `precopy.topology_change`,
  `session_copy.SessionCopy`, `event_copy.EventCopy`,
  `record_copy.RecordCopy`.
- `src/kohakuterrarium/terrarium/runtime_prompt.py`: event-driven
  per-creature prompt refresh on `TOPOLOGY_CHANGED`,
  `CREATURE_STARTED`, `CREATURE_STOPPED`, `OUTPUT_WIRE_ADDED`,
  `OUTPUT_WIRE_REMOVED`, `PARENT_LINK_CHANGED`.
- `src/kohakuterrarium/terrarium/resume/resume.py`: `resume_into_engine`,
  which rebuilds the team from its saved manifest.
- `src/kohakuterrarium/terrarium/events.py`: `EngineEvent` taxonomy,
  `EventFilter`.
- `src/kohakuterrarium/session/store/`: `SessionStore` API used
  by the coordinator.

## See also

- [Dynamic graph](../multi-agent/dynamic-graph.md): the user-facing
  mental model this implements.
- [Session persistence](session-persistence.md): the underlying
  `.kohakutr` file format and per-creature resume.
- [Terrarium](../multi-agent/terrarium.md): the engine contract.
