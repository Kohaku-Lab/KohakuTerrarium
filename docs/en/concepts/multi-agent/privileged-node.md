---
title: Privileged node
summary: A creature that may change its whole graph. Every other creature changes only the team below it.
tags:
  - concepts
  - multi-agent
  - privileged
  - root
---

# Privileged node

## What it is

Every creature in a [graph](../glossary.md#graph) holds the
[group tools](../glossary.md#group-tools) and leads the part of the graph
below it: the creatures it spawned, and the ones they spawned. A
**privileged node** leads the whole graph. It may change every creature and
channel in it, whoever made them, except another privileged node: only the
user removes, stops, pauses or kills one of those.

Structurally it is just another creature: same config, same modules, same
lifecycle. The difference is one runtime flag, `creature.is_privileged`.

- A creature the **user** adds is privileged: from the web, the CLI, the API,
  or `Terrarium.add_creature(...)` in a program.
- A creature **another creature** spawns is not, and has a limited
  [spawn budget](#how-far-a-team-may-grow).
- A **recipe** says it itself: the `root:` node and members marked
  `privileged: true` are privileged, every other member is an ordinary
  creature with the default budget.

## Why it exists

Two needs share the same answer:

1. **A graph that can edit itself.** Multi-agent work often discovers
   the team shape mid-task. Every creature shapes its own part; the flag
   identifies the ones that may reshape the whole.
2. **A user-facing surface.** When a human is interacting with a
   graph, they need a single counterparty to talk to. That node
   typically wants the same authority (see what's happening, spawn
   helpers, rewire channels), so it makes sense for the user-facing
   node to also be privileged.

The `root:` recipe keyword captures the second case as a one-line
shorthand: declare a privileged node and apply the standard
"user-facing root" wiring (a `report_to_root` channel everyone reports
into, root listening on every other channel in the graph). The
underlying mechanism is the privilege flag plus the wiring; "root" is
just the convention.

## Who may do what

"Own team" is the creature itself and everything below it.

| Tool | Ordinary creature | Privileged node |
|---|---|---|
| `group_status` | sees the whole group; reads the messages of channels it is on | same, all messages |
| `group_add_node` | while its limit has room | always |
| `group_remove_node`, `group_control_node` | the creatures below it | every creature that is not privileged |
| `group_channel` | see below | every channel |
| `send_channel` | on the channels it is wired to send on | on every channel, without a wire |
| `group_wire` | from its own team, to its own team, its creator or a privileged node | any |
| `group_send` | to its creator, its own team or a privileged node | any |

Nobody uses these tools on itself, and only a privileged node or the user may
make a change that cuts the graph in two.

**Channels.** A channel is open unless it is closed. Everybody joins an open
one with their own team; into a closed one, only the side of its creator and
privileged nodes add members. A creature changes, closes or deletes a channel
its team made, or one that only its team uses. It may take outsiders off a
channel its team made, or delete it under them; they get a message about it.
It never puts an outsider on a channel. The inbox channel each creature of a
recipe has belongs to that creature and is closed.

A privileged node sends on every channel of the group, closed ones and those
that only creatures on another machine use included. Wiring says who hears
whom, and that it does not change: it hears only the channels it listens to.

**When work is done.** A creature is told who created it, and sends that one its
result with `group_send`. Its creator need not ask or wait in a call: it ends its
turn, and the answer starts the next one. A creator is also told

- when the first task of a creature ended without an answer, with the last text of
  that creature's own chat, once nothing below it works any more and nobody may
  still write to it on a channel. One that asked a question on a channel waits, also
  over a restart of KT, for those who work, who wait for the user, or whom the restart
  cut off, and up to a minute for one on a machine that is away;
- when a turn of it fails or reaches a limit, once until a turn ends well again;
- when KT ended in the middle of the first task and the creature waits for the user to
  have it go on. This starts no turn of the creator: it reads it with its next one. The
  creature is shown as cut off, with **Continue**, and still owes its answer.

A turn that the user asked for or stopped is not told. An output wire that already
brings the turn to the creator takes the place of the note, and so does what the
creature says in that turn on a channel its creator hears. Whoever creates a channel
is on it.

**Removal.** The children and the channels of a removed creature go to the
creature that spawned it. `subtree: true` removes everything below it too.
Without a creator above, they belong to no creature: privileged nodes and the
user manage them.

## How far a team may grow

A limit is the number of living creatures that may be below a creature at the
same time. Everything below counts: its children and what they spawned. A
child's team is therefore always part of its creator's team, and removing any
of them makes room.

- A privileged node has no limit.
- The creatures it spawns are the first generation and may have **16** below
  them. Each further generation gets half: 8, 4, 2, 1. The sixth gets 0 and has
  no `group_add_node`.

`first` (16) and `ratio` (0.5) are yours to set: for the whole KT in Settings,
for one line in the config of its topmost creature
([`spawn:`](../../reference/configuration.md#spawn-limits)), and for a running
line on that creature in the graph. `first` may be `unlimited`; a `ratio` of 1
means no decrease. A single creature can get a number of its own, `limit`.

A creature that is full is told so when it spawns another one, and may ask its
creator or you for more. The graph marks it with a button that doubles its
number. A child's own config, and the `spawn_limit` argument of
`group_add_node`, only lower what it would get.

A recipe's `max_creatures` is the size its author planned for the whole graph. It
stops nobody: when a creature adds one more, the result says how many there are
now and how many were planned, and `group_status` shows both numbers.

Creator, generation, limits, channel owner, closed state and `max_creatures`
are saved with the session and survive resume, merge and split.

## How we define it

Three ways to make a node privileged:

### 1. The `root:` recipe keyword

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md     # team-specific delegation prompt
    controller:
      reasoning_effort: high
  creatures:
    - name: coder
      base_config: "@kt-biome/creatures/swe"
```

The recipe loader builds the node, marks it privileged, opens (or
reuses) a `report_to_root` channel, makes every other creature wired
to send on it, and makes the node listen on every other channel in the
graph. Like every privileged node it sends on all of them without being
wired to. It is also mounted as the user-facing surface (TUI / CLI / web
tab). To the group tools it is a privileged node like any other.

### 2. Inline `privileged: true` on a recipe member

```yaml
terrarium:
  creatures:
    - name: planner
      base_config: "@kt-biome/creatures/general"
      privileged: true
```

Used when you want a privileged member that isn't the user-facing
surface; for example, a privileged "supervisor" sitting alongside
several workers, with a separate user-facing root.

### 3. Adding a creature yourself

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    sup = await engine.add_creature("@kt-biome/creatures/general")
    assert sup.is_privileged

    # An ordinary member, as in a recipe:
    worker = await engine.add_creature(
        "@kt-biome/creatures/swe", graph=sup.graph_id, is_privileged=False
    )

    # Root-style wiring (report_to_root + listen on every channel):
    await engine.assign_root(sup)
```

`is_privileged` left out means privileged, unless `parent_creature_id` names
the creature that spawned the new one.

## How we implement it

- **Privilege flag:** `Creature.is_privileged`, a runtime property of
  the creature handle, not the underlying agent config.
- **Rules:** every group tool asks `terrarium/tools/permission.py`; who is
  below whom comes from `terrarium/graph/ownership.py`, the spawn limits from
  `terrarium/spawn/budget.py`.
- **Tool registration:** `terrarium/tools/group.py:sync_group_tools` gives
  every creature the group tools and takes `group_add_node` away from one
  whose limit is 0.
- **Recipe `root:`:** the recipe loader calls `assign_root_to` after
  the node is built. `terrarium/root.py:assign_root_to` ensures the
  `report_to_root` channel exists, wires every other creature in the
  graph to send on it, makes the privileged node listen on every
  pre-existing channel, and marks it privileged.
- **Topology refresh:** the runtime-prompt subscriber listens for
  `TOPOLOGY_CHANGED` events and regenerates the "graph awareness"
  block on every creature affected by the change: its channels and
  wires, whose team it leads, and how far that team may grow.
  `group_status` lists the members.

## What you can therefore do

- **User-facing conductor.** The user asks the privileged node "have
  the SWE fix the auth bug, then have the reviewer approve it." The
  node sends messages through channels and watches `report_to_root`
  for completion.
- **Dynamic team construction.** A creature calls
  `group_add_node` to spawn specialists, `group_channel` to declare
  channels, `group_wire` to add output-wiring edges, and
  `group_control_node` / `group_remove_node` to wind members down.
- **Teams of teams.** A lead spawns a specialist, the specialist its own
  helpers and a closed channel for them. The lead can still stop, rewire or
  remove any of them; a sibling team cannot.
- **Multiple privileged nodes per graph.** Nothing requires there to
  be exactly one. A graph can carry a user-facing root plus a
  privileged supervisor, or several supervisors splitting the team.
- **Observability pivot.** A root-style privileged node auto-listens
  on every channel and receives `report_to_root` traffic, so it's a
  natural place to run summarisation plugins, alerting rules, etc.

## Don't be bounded

Graphs without any privileged node are perfectly valid: think
headless pipelines, cron-driven coordination, batch jobs. Their members
still grow and manage teams of their own.

## See also

- [Terrarium](terrarium.md): the engine the graph and its
  privileged nodes live inside.
- [Dynamic graph](dynamic-graph.md): how the group tools mutate
  topology and how the engine reacts.
- [Multi-agent overview](README.md): where privileged nodes fit in
  the model.
- [group_* tools in reference/builtins.md](../../reference/builtins.md):
  the arguments of each tool.
