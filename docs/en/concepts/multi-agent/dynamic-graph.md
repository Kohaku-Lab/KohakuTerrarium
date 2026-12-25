---
title: Dynamic graph
summary: Why the terrarium's graph mutates at runtime. Covers connected components, auto-merge / auto-split, the in-graph "graph editor", and what session lineage costs and buys.
tags:
  - concepts
  - multi-agent
  - graph
  - hot-plug
---

# Dynamic graph

## What it is

A [terrarium](terrarium.md) is not a fixed shape. The set of creatures
running, the channels between them, and which creatures share a
session can all change at runtime, without restart, without
re-instantiating creatures that aren't affected, and without losing
history.

The engine models the live system as a **graph** of creatures
connected by channels. Each connected component of that graph is a
separate "graph id" with its own shared environment and its own
session store. When the topology changes, the engine reacts:

- A new creature is added → it lands in a fresh singleton component
  by default, or joins a specific component if the caller said so.
- A new channel wire crosses two components → they **auto-merge** into
  one component (and one merged session store).
- A creature or channel is removed → if connectivity is broken, the
  component **auto-splits** into the new connected pieces (and the
  session store is duplicated into each side).

All of this is structural work the engine performs deterministically
in response to mutation calls. The creatures inside the graph don't
make these decisions; the engine does.

## Why it exists

A static-topology multi-agent runtime can't express the things people
actually want to do at runtime:

- A privileged node decides mid-task that it needs a specialist it
  hadn't thought of, and wants to spawn one.
- Two independent sessions running side-by-side want to merge into a
  single conversation when one of them needs help from the other.
- A creature finishes its job and should be torn down without
  affecting anyone else; if it was a bridge between two halves, those
  halves should keep running independently.
- A team should be observable from outside without anyone in the team
  knowing they're being watched, and observation should track creature
  identity even as creatures come and go.

Making the graph dynamic, and giving the engine the bookkeeping
responsibility, lets all four work without per-recipe special
casing.

## The mental model

Each connected component is a **graph**. Two creatures are in the
same graph if and only if there is a path between them through one of
three edges: a channel they share (listening or sending), a parent
link (a creature spawned by another), or the same session member
group (creatures the user put into one session by hot-plugging or
merging a recipe). The graph is the unit of:

- **Shared environment.** Channels declared in a graph live in that
  graph's `Environment`; only creatures in the graph see them.
- **Session.** One `.kohakutr` file backs one graph. Creatures in the
  same graph share history; creatures in different graphs do not.
- **Group tools.** Privileged operations (spawn, remove, channel CRUD,
  output-wire CRUD) act on the caller's graph.

Components are not declared. They are **derived** from the channel
adjacency at any given moment. A change in connectivity rederives
them.

## What can change at runtime

| Operation                       | Effect on topology               | Effect on session store              |
|---------------------------------|----------------------------------|--------------------------------------|
| `Terrarium.add_creature`        | New singleton component (default), or join named graph | Attaches when the graph has a store |
| `Terrarium.remove_creature`     | May split if the creature was a bridge | Split-side bookkeeping (duplicate) |
| `Terrarium.bud`: a creature [becomes two](../../guides/become-two.md) | A second creature in the same graph, on the same channels, without the output wires | None: the shared past is stored once |
| `Terrarium.add_channel`         | No connectivity change           | None directly                        |
| `Terrarium.remove_channel`      | May split if the channel was the only path | Split-side bookkeeping       |
| `Terrarium.connect(a, b, ...)`  | If `a`, `b` in different graphs → merge | Merge stores; record `parent_session_ids` |
| `Terrarium.disconnect(a, b, ...)` | May split                      | Split-side bookkeeping               |
| One line taken off a channel: the graph page, ktui, `group_channel` | May split: that creature hears or sends no more, the others go on as before | Split-side bookkeeping |

The same mutations are surfaced to the creatures inside the graph as the
[group tools](../glossary.md#group-tools) (`group_add_node`,
`group_remove_node`, `group_control_node`,
`group_channel`, `group_wire`). Together they act as the in-graph
**graph editor**: a creature evolves its own team mid-run by calling
tools, a [privileged node](privileged-node.md) the whole graph, with every mutation
emitting an `EngineEvent` so observers and runtime prompts stay in
sync.

## Auto-merge

A merge happens when a connect crosses two graphs. The engine:

1. Unions the two graphs in the topology layer (creature ids, channel
   declarations, listen / send edges).
2. Unions the two `Environment`s: every channel object from the
   dropped graph moves into the surviving environment, and existing
   channel triggers are re-injected against the surviving env.
3. Merges the two session stores into one new store at the surviving
   graph's path. Every event from both old stores is copied into the
   new store; the new store records `parent_session_ids` for lineage
   and a `merged_at` timestamp.
4. Repoints every affected creature's `graph_id` to the surviving
   graph.
5. Emits a `TOPOLOGY_CHANGED` event with `kind="merge"`,
   `old_graph_ids`, `new_graph_ids`, and `affected_creatures`.

After the merge, traffic on any pre-existing channel from the dropped
graph routes through the merged environment, and session writes
target the merged store.

## Auto-split

A split happens when a removal severs the only connectivity path
between two halves of a graph. The engine:

1. Computes connected components on the post-mutation topology.
2. The largest component keeps the original graph id. Other
   components are minted fresh ids.
3. Allocates a fresh `Environment` per new component and registers
   that component's channels in it.
4. Re-injects every affected creature's channel triggers against the
   new env's channel objects (so messages flow on the correct live
   registry).
5. Duplicates the pre-split session store into each new component's
   path. Each child store inherits the full pre-split history and
   records `parent_session_ids` for lineage and a `split_at`
   timestamp.
6. Emits a `TOPOLOGY_CHANGED` event with `kind="split"` and the new
   graph ids.

History is never lost on a split, only duplicated. Branching
sessions diverge from the same starting point.

Members of one session member group are never split from each other:
they leave only through an explicit remove.

## Resume: the session holds the graph

A session keeps the graph as it was last: its creatures with the config each
one runs on, their folders and rights, who created whom, the channels, who
listens and sends, and the output wiring. `kt resume` and every other way to
resume rebuild exactly that, and then put the saved conversations back.

This means:

- What changed at runtime is still there: creatures that were added or
  removed, new channels, what a merge joined or a split parted.
- The recipe and the creature folders are not read again. Editing them changes
  sessions started afterwards, not saved ones.
- A session without this record, from an older version, is rebuilt from the
  recipe or config path in its metadata, and gets the record then.
- `parent_session_ids`, `merged_at` and `split_at` lead to the sessions that
  were merged or split into this one.

## Who may change what

A creature changes its own team: the creatures it spawned, the ones they
spawned, and the channels they made. A
[privileged node](privileged-node.md) changes the whole graph except other
privileged nodes. Creatures the user adds are privileged; spawned ones are
not, and how many creatures may live below them is
[limited](privileged-node.md#how-far-a-team-may-grow). A change that cuts the graph in two is left to privileged nodes and
the user. The [privileged node](privileged-node.md#who-may-do-what) page has
the full table.

## Observability

Every topology mutation emits an `EngineEvent`:

- `CREATURE_STARTED` / `CREATURE_STOPPED`
- `OUTPUT_WIRE_ADDED` / `OUTPUT_WIRE_REMOVED`
- `PARENT_LINK_CHANGED`
- `TOPOLOGY_CHANGED` (merge / split / nothing, with old + new graph
  ids and affected creatures)
- `CREATURE_ADDED` / `CREATURE_TURN` / `CHANNEL_MESSAGE`

A subscriber filters with an `EventFilter` over kinds, creature ids,
graph ids, and channels. The web dashboard uses this stream for live
panels; the runtime-prompt subscriber uses it to refresh affected
creatures' system prompts when the graph around them changes (so a
root's "graph awareness" block is always current).

## Don't be bounded

A static recipe with no runtime changes is the simplest mode and the
right default. Reach for hot-plug and group-tool authoring when the
work itself is dynamic: open-ended research where the team shape is
discovered as you go, ad-hoc rescue where one session pulls another
in, parallel exploration where branches split and merge.

## See also

- [Terrarium](terrarium.md): the runtime engine the graph lives
  inside.
- [Privileged node](privileged-node.md): the creature that carries
  the group tools; promoted via the `root:` recipe keyword or
  inline `privileged: true`.
- [impl-notes / graph and sessions](../impl-notes/graph-and-sessions.md):
  how the merge / split bookkeeping is actually implemented.
- [group_* tools in reference / builtins](../../reference/builtins.md):
  the group-tool surface.
