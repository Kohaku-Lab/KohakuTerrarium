# terrarium

The runtime engine for creature graphs.

A `Terrarium` hosts every running creature in the process. It runs no LLM and
has no reasoning loop: intelligence lives in the creatures it hosts. What it
owns is **structure**: which creatures share a connected component (a graph),
which channels exist between them, where each turn-end output is delivered,
which session store backs which graph, and the bookkeeping that follows when
the topology changes. A solo agent is a one-creature graph; a team is a
connected graph wired by channels and output wiring.

Management concerns above the engine (catalog, identity, active sessions,
persistence, attach, editors) live in `studio/`, which drives the engine
through the `TerrariumService` abstraction in `service/`.

## Mental model

- **Graph**: a connected component of creatures linked by channels. Adding a
  creature joins a graph (default: a fresh singleton). Connecting across
  graphs auto-merges them; disconnecting or removing a bridge auto-splits.
  Each merge or split coordinates the session stores and records lineage.
- **Creature**: a live `Agent` plus engine-side metadata (`graph_id`,
  `is_privileged`, `listen_channels`, `send_channels`, `parent_creature_id`).
- **Channels** are broadcast-only: every listener receives every send. Who reads a
  message at once and who later is a rule (`attention/README.md`).
  **Output wiring** provides deterministic pipeline edges for turn-end output.
- **Privileged node**: every creature has the `group_*` tools and acts with them
  on the creatures it spawned; a privileged one acts on the whole graph
  (`tools/permission.py`). A creature the user adds is privileged, one spawned
  by a creature is not. `assign_root` adds the user-facing wiring.
- **Drive**: a durable per-graph work resource delivered to creatures; see
  `drive/README.md`.
- Topology is pure data (`graph/topology.py`). Live changes go through topology
  pure functions, then environment updates, then session coordination, and
  emit `EngineEvent`s. The engine bus carries structure events only:
  `TOPOLOGY_CHANGED`, `CHANNEL_MESSAGE`, creature lifecycle
  (`CREATURE_ADDED` / `STARTED` / `STOPPED`), output-wire and parent-link
  changes, and `DRIVE_*` events. Per-creature content (text chunks, tool
  activity, errors) flows through the typed turn surface instead
  (`Creature.run_stream` / `Creature.attach`).

## Layout

Families are packages with the family prefix dropped; unit tests mirror the
tree under `tests/unit/terrarium/`.

```
terrarium/
├── __init__.py            lazy public facade (Terrarium, Creature, services, events, ...)
├── engine/                the engine
│   ├── engine.py          Terrarium: graph and session lifecycle, creatures, channels, wiring
│   ├── creature_add.py    creature construction and insertion
│   └── observability.py   event subscription and status
├── creature/              the per-creature handle
│   ├── host.py            Creature: chat(), inject_input(), status, graph metadata, build_creature
│   ├── handle.py          CreatureHandle (config-level wrapper)
│   ├── changes.py         files changed where a creature works, off the event loop
│   ├── modules.py         plugins, native tools and tools of a creature, as settings
│   ├── settling.py        what a creature is given when it is added, before it may work
│   └── ops.py             pure agent-touching helpers shared with studio.sessions
├── graph/                 graph model
│   ├── topology.py        pure-data graph / channel model, merge and split deltas
│   ├── snapshot.py        runtime snapshot and replay (+ leftovers.py)
│   ├── manifest.py        versioned reconstruction manifests (+ checkpoint.py)
│   ├── team.py            what a graph shares (notes, MCP servers), tied to its creatures
│   └── identity.py        graph-local creature identity (+ identity_engine.py guards)
├── attention/             who reads a channel message at once, and who later
├── channels/              channel layer (channels.py) and disconnect / split lifecycle
├── session/               engine-owned session stores
│   ├── autosession.py     session_dir autosession: one store per graph
│   ├── coord.py           merge / split coordination
│   ├── facts/             what a new file says of itself: lineage, owners, seals, who left
│   │                      (+ renamed_guards.py)
│   ├── event_copy.py  successor.py  unload.py  observers.py
│   └── parting/          a branch of what another machine recorded alone
├── resume/                adopt a saved session into a live engine
│   ├── resume.py  manifest.py  workspace.py
│   ├── lost_manifest.py   a manifest for a team saved without one that no recipe can describe, or not yet
│   └── not_restored.py    warns of objects that a file cannot hold
├── recipe/                apply a TerrariumConfig recipe
│   ├── loader.py  apply.py  transaction.py  identity.py  discard.py  remote.py
│   ├── again.py           a saved graph as its recipe describes it now
│   ├── carried.py         a recipe or creature with all it names, for another machine
│   └── written/           the recipe of a live graph: own.py (the config a member builds on)  switched.py
│                          (what was switched and set while it ran)  differences.py  graph.py
├── tools/                 the group_* tool surface
│   ├── group.py           registration; every creature has them all
│   ├── spawn/             group_add_node: spawn.py  place.py  bud.py  elsewhere.py
│   └── lifecycle.py  channel.py  send.py  status.py  wire.py  common.py  hooks.py  context.py
├── budding/               a creature becomes two, and takes the second one back
├── service/               TerrariumService abstraction
│   ├── service.py         the Protocol and LocalTerrariumService
│   ├── remote.py          RemoteTerrariumService (Lab APP calls)
│   └── dto.py  wire.py  history.py  history_remote.py  subagent.py  local_command.py  command_inventory.py
├── multi_node/            MultiNodeTerrariumService: one local engine plus N remote workers
│   └── service.py  cluster.py  routing.py  soon.py  late.py  taking.py  runtime_options.py  channels/  away/  group/  own/
├── wiring/                deterministic turn-output routing (wiring.py, output.py resolver)
├── drive/                 the Drive runtime resource
├── commands/              /bud, /give-back, /drives, /spawn, /unsent: commands that act on a graph
├── task/                  one task given from outside, until the creature and its team rest: order.py  work.py  news.py  rest.py  account.py
├── guest/                 the seat of an agent outside KT: seat.py  record.py  talk.py  requests.py
├── events.py              EngineEvent, EventKind, EventFilter
├── root.py                assign_root privileged-node promotion
├── runtime_prompt.py      keeps each creature's prompt in sync with its group
├── observer.py            non-destructive channel observation
├── output_log.py          per-creature output capture
└── config.py              terrarium config loading and topology prompt
```

## The service layer

`TerrariumService` (in `service/service.py`) captures every operation Studio
performs on a runtime. Three implementations:

- `LocalTerrariumService`: direct in-process calls on a `Terrarium`.
- `RemoteTerrariumService`: a Lab APP-backed proxy with the same surface.
- `MultiNodeTerrariumService`: a composite for `lab-host` mode, with a
  `creature_id -> home_node` registry that routes per-creature operations and
  fans out global reads.

There is one way to ask several machines, `multi_node/soon.py`: `list_soon` for the
creatures, `ask_soon` for anything else (`node_call_each(soon=True)` for a node operation).
Each answers with what is known at once; the answer of a late machine is taken in when it
comes and told through `service.on_machines`. `multi_node/late.py` knows who is late and what
it said last, `multi_node/taking.py` takes in what a machine says it runs.

What a machine said last is for what is shown. It is kept with the time it was asked, every
reader gets a copy, and who reads while an earlier request is under way hears of the next one.
An order is never decided from it, and nothing is said to be missing or to have failed by it:
`list_until` and `channel_named` wait for the late machines before they say so, `list_soon`
names those whose answer is an earlier one, and whoever cannot do without a machine names it,
`list_creatures(nodes=...)`, or asks it by itself (`graphs_with`, `ask_each`).

The node process of this computer can be held up by one step of one creature, or start again.
What is read then comes through `unless_held_up` (`multi_node/own/held_up.py`): what is saved
from the session file (`read_creature` for one creature, `read_live` for a session,
`read_running` for Drives), and what only the process knows from its last answer (`let_last`
names those operations). A new route that only reads goes the same way; one that changes
something asks the process and waits for it.

A team across machines is known by its links (`multi_node/record.py`). Studio keeps it
in the host's copy of every member's session (`studio/sessions/cluster/saved_teams.py`),
so a host that starts again knows it, those included whose machine is away
(`multi_node/away/absent.py`). What a machine joined or parted while it was away is settled
when its sessions run again; if the host restarts in between, the team is the one on
file and that change is lost.

## The group tool surface

Registered on every creature (one with other tools for it, as a Gems, has `Creature.own_ways`): `send_channel`, `group_send`, `group_status`,
`group_add_node`, `group_remove_node`, `group_control_node`, `group_channel`,
`group_wire`. A creature that may not spawn has no `group_add_node`.

What a call may do is decided in `tools/permission.py`: a creature acts on
itself and on everything below it (`graph/ownership.py`), a privileged one on
the whole graph except other privileged creatures, and it sends on every channel
without a send edge. How far a team may grow is
in `spawn/budget.py`: how many creatures may live below one, by its generation.
`spawn/planned.py` says how a group stands to the size its recipe plans for, which
holds nobody back.
`spawn/settings.py` holds the numbers of the whole KT, `spawn/host_settings.py` what a
host has set for the creatures of its workers, and `spawn/answer.py` knows
whether a creature has answered its creator, who is told when it never will, or, by
`spawn/cut_off.py`, that a restart of KT cut its first task off.
What it owes, and what its creator heard of it, is its `Duty` (`spawn/duty.py`);
`spawn/elsewhere.py` asks for those that work on other machines, and `spawn/given.py`
knows whether the work a creature gave away still goes on, which a goal waits for.
`spawn/money.py` counts what a creature, those it spawned and its buds cost together, on
all machines, and has them end their turns when a limit in money above them is reached.

## Key entry points

```python
from kohakuterrarium import Terrarium

engine, creature = await Terrarium.with_creature("@kt-biome/creatures/swe")
async for chunk in creature.chat("Explain this project"):
    print(chunk, end="")
await engine.shutdown()
```

- `Terrarium(session_dir=...)`: turns on autosession (one store per graph);
  without it, persistence is opt-in per call.
- `await Terrarium.with_creature(config)`: an engine plus one running creature.
- `await Terrarium.from_recipe(recipe)`: an engine plus a multi-creature recipe.
- `await Terrarium.resume(...)` / `engine.adopt_session(...)`: restore a saved session.
- `await engine.add_creature(config, graph=None, start=True)`: add to an existing or new graph.
- `await engine.bud(creature, task=...)` / `give_back(bud)`: a second creature with the same past; it hands over what it learned and leaves.
- `await engine.connect(a, b, channel=...)` / `disconnect(...)`: wire or unwire graph edges; may merge or split graphs.
- `await engine.wire_output(creature, target)`: deterministic turn-output routing.
- `await engine.assign_root(...)`: promote a privileged node.
- `engine.subscribe(EventFilter(...))`: observe structure events (topology changes, channel messages, creature lifecycle, output wiring, Drive).
- `await engine.wake(creature)`: start a stopped creature; user input calls it so a message reactivates a stopped creature.
- `await engine.shutdown()`: stop all creatures.

Use `Studio` when you also need the package catalog, settings and identity,
saved-session persistence, attach policies, or editor workflows.

## Dependency direction

- Imports: `core/`, `bootstrap/`, `builtins/`, `modules/`, `session/`, `utils/`.
- Imported by: `studio/`, `api/`, `cli/`, `compose/`, `laboratory/`, and the group tools.
- `terrarium/` may depend on `core/`; `core/` must never depend on `terrarium/`.

## See also

- `drive/README.md`: the Drive resource.
- `budding/README.md`: how a creature becomes two.
- `../studio/README.md`: the management facade above the engine.
- `../core/README.md`: `Agent` and channel primitives.
- `docs/en/concepts/multi-agent/terrarium.md`: the runtime mental model.
- `docs/en/guides/programmatic-usage.md`: embedding examples.
