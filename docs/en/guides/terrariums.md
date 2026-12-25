---
title: Terrariums
summary: Horizontal multi-agent with channels, output wiring, privileged nodes, hot-plug, and observation.
tags:
  - guides
  - terrarium
  - multi-agent
---

# Terrariums

For readers composing several creatures that need to cooperate.

A **terrarium** is the runtime engine that hosts every running creature in the process. A standalone agent is a 1-creature graph; a multi-creature team is a connected graph wired by channels. The engine owns lifecycles, shared channels, hot-plug, output wiring, and the topology + session bookkeeping that follows graph changes. It runs no LLM and has no reasoning loop; the LLMs live in the creatures inside it. What the engine *does* decide is structural: which creatures share a connected component, which channel triggers fire on which agents, where each turn-end output gets delivered, which session store backs which graph. Creatures do not know they are in a terrarium; they listen on channel names, send on channel names, and the engine makes those names real.

A `terrarium.yaml` config is a **recipe**: a sequence of "add these creatures, declare these channels, wire these edges" applied to the engine.

Concept primer: [terrarium](../concepts/multi-agent/terrarium.md), [privileged node](../concepts/multi-agent/privileged-node.md), [dynamic graph](../concepts/multi-agent/dynamic-graph.md), [channel](../concepts/modules/channel.md).

We treat terrarium as a **proposed architecture** for horizontal multi-agent: the pieces work together (wiring + channels + hot-plug + observation + lifecycle pings to root), and kt-biome's three terrariums exercise them end to end. What we're still learning is the idiom; see [position, honestly](#position-honestly) below and the [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md).

## Two creatures together

No file is needed for that. In a session that runs:

- **Tell the creature you talk to**: "Get a second creature that checks your work." It adds one,
  gives it the task and tells you what came of it. You can also name the creature it should take.
- **Add one yourself**: **+** beside **Creatures** in the session. Then say to one of them what
  the other is there for: they can write to each other.
- **Let them talk in a room**: **+** beside **Channels**, with both as members. What one says
  there, the others hear, and you can write there too.

To start such a team again and again, right-click its session in the left column → **Save this team…**:
from then on **New session** → **A team** offers it, and Studio has it. Or write a recipe as below. Two creatures use about twice the tokens of one: worth it when they do different
things, such as writing and checking.

## Where to set it

| To do | Web page, desktop app | ktui | Command line, files |
|---|---|---|---|
| Write a team as a recipe | | | A folder with a `terrarium.yaml` |
| Start one | **New session** → **A team** | | `kt run <recipe>`, `kt-ui <recipe>` |
| Add a creature or a channel to a running session | **+** beside **Creatures** or **Channels** in the session; the graph → **Add** | The Graph page (`alt+2`), or `/spawn` | `--add`, `--channel` of `kt run` |
| Change who hears whom | The members of the channel; the graph | The Graph page | `channels` and `output_wiring` in the recipe |
| Set how far a team may grow | Settings → **Behaviour**; for one creature, its details in the graph | `ctrl+k` → **Spawned creatures** | `kt config spawn` |

## Config anatomy

```yaml
terrarium:
  name: swe-team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md    # team-specific delegation prompt, co-located with the terrarium
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]            # deterministic edge: every swe turn → reviewer
      channels:
        listen:   [tasks, feedback]
        can_send: [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"
      system_prompt_file: prompts/reviewer.md   # reviewer role expressed as a prompt, not a dedicated creature
      channels:
        listen:   [status]
        can_send: [feedback, results, status]  # conditional: approve → results, revise → feedback
  channels:
    tasks:    "work items the team pulls from"
    feedback: "review notes routed back to the writer"
    results:  "approved drafts"
    status:   "broadcast status pings"
```

- **`creatures`**: same inheritance and override rules as standalone creatures. Each creature additionally gets `channels.listen` / `channels.can_send` plus optional `output_wiring`.
- **`channels`**: declared by name with an optional one-line description. All channels are broadcast: every listener sees every send. There is no queue / consume mode at the engine layer.
- **`output_wiring`**: per-creature list of targets that receive this creature's turn-end output automatically. See [Output wiring](#output-wiring).
- **`root`**: optional user-facing creature promoted to manage the graph; see below. kt-biome does not ship a standalone `root` creature; each terrarium brings its own `prompts/root.md`.

Field reference: [reference/configuration](../reference/configuration.md).

### Inputs of the creatures

A creature in a recipe uses the `input` its config declares, inherited or its
own, so a webhook or a chat bot can start the team. An input that reads the
terminal (`cli`, `tui`, or none declared) is left out: one terminal cannot serve
a whole team, and `kt run` decides who takes what you type (see `--mode` in the
[CLI reference](../reference/cli.md)). Sessions that Studio and `kt serve` start,
and resumed sessions, run no declared input; their messages come from the
connected clients.

To use a creature with an input of its own as a plain member, take the input
out in the recipe:

```yaml
creatures:
  - name: triage
    base_config: ./creatures/webhook_bot
    no_inherit: [input]
    input: { type: none }
```

## Recipes stay graph-only

A recipe describes **structure**: which creatures exist, which channels
exist, which edges are wired. It never carries runtime resource
configuration. In particular, a recipe carries **no [Drive](../concepts/multi-agent/drive.md)
fields** — no runtime toggle, no registration selection, no seed Drive
records. All existing recipes remain valid with zero Drive awareness.

Drive runtime configuration is an explicit `Terrarium(...)` constructor
argument, applied *around* recipe application, not inside it:

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)

# The engine is configured with its runtime capabilities; the recipe only
# adds creatures/channels/wiring. The already-configured engine injects its
# Drive capabilities into every creature the recipe creates.
async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
) as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    # ... create Drive records explicitly here via the service ...
```

`from_recipe`, `resume`, and `with_creature` forward the same explicit
Drive arguments to the constructor; the recipe object is untouched.
Applying one recipe to two differently-configured engines can therefore
produce different Drive capabilities. Managed products (web, TUI, `kt`)
resolve these arguments from [`drive-settings.yaml`](../reference/configuration.md#drive-settings-drive-settingsyaml)
through Studio; the low-level engine never reads that file. See
[Programmatic Drive](programmatic-drive.md).

## Auto-created channels

The runtime always creates:

- One channel per creature, named after it, so others can DM it via
  `send_channel`.
- A `report_to_root` channel, if `root` is set, wired so every other
  creature can send on it and only root listens.

You do not need to declare these.

## How channels connect

For each creature, for each `listen:` entry, the runtime registers a `ChannelTrigger` that brings each message to the creature ([who reads it at once](#who-reads-at-once)). The system prompt receives a short topology paragraph telling the creature which channels it listens to and which it can send to. For a privileged creature the latter is every channel of the graph.

Every creature has the `send_channel` tool. It takes `channel` and `message`; `reply_to` answers one message and
quotes its beginning. Each message carries a short id for that.

## Talk in a channel

On the web page a channel is a chat room. Choose it under **Channels** in the list on the left of the session.

- What you write reaches every creature that listens there. Your messages are on the right.
- **@** picks a name to write into the message. That creature reads it at once; the others get the message as well. `all` is everyone.
- **Reply** on a message quotes it.
- The list of members beside the room shows who listens and who writes, and lets you change that. A creature of the
  session joins there with one click, **New creature…** starts another, and a removal can be undone.
- A new member gets the earlier messages that are still open: of the last 200 those that nobody answered with
  **Reply** and that name nobody else. One that names it, it reads at once; of the others the last 20 come with its next
  turn. It can read all earlier messages itself with `group_channel`.
- The list of members also stops one creature: **Stop …** ends what it does now, the others go on.
- While somebody works there, a red stop stands beside the text field. It stops all of them at once, also a team that
  goes on answering itself. What they told each other until then stays, and they read it with your next message.

What you have read is kept with the session: another page, a phone or a later day starts at the line
**New messages**. The row of the session on the first page shows the newest message of its rooms and how many are new.

To find what was decided, open the list of members: **Decisions** stands above it, and the field **Find in #…**
finds messages by their words or their writer. Choosing one goes to its place in the room. A creature marks its own
message with `decision` in `send_channel`; you mark any message with **Mark as decision**, and take the mark away again.

In ktui, a channel is one of the conversations: `alt+↑` and `alt+↓` step to it, and `/find` shows its decisions and
finds its messages. See [ktui](ktui.md#several-creatures).

### Who reads at once

Write `@name` to have one creature read your message at once, `@all` for everyone.
Without a name those answer who are in the conversation; when nobody is, everyone
reads it, and each of them is told who reads it too. To give work to one creature, name
it: without a name, several may take it up. When two
messages cross, each reader is told that the sender had not read its last one yet. What creatures say without a name the others read a little later, together.
Under a message, **Reads later** names them; press a name, or the line for all, and
they read it now. In `kt ui`, `n` on a picked message or `/now` does the same.

When it reads is set for a channel under its members, for one creature there with
**When it reads...**, and for the whole KT in Settings → **Behaviour**. See
[When a channel message is read](../reference/configuration.md#when-a-channel-message-is-read).

## Running a terrarium

```bash
kt-ui @kt-biome/terrariums/swe_team
```

[ktui](ktui.md) shows the whole team: every creature and every channel is a
conversation, and `alt+↑` and `alt+↓` step through them. What you write in a
channel is sent on it as `human`: that is how you hand a team without a root its
first task. The Graph page (`alt+2`) shows who sends and listens where. To start
a team on the web page, use **New session**.

`kt-ui` and `kt run` take a recipe wherever they take a creature: a folder with a
`terrarium.yaml`, the recipe file itself, or a package reference. `kt run` is for
scripts and for teams nobody watches:

- `--mode ktui|tui|cli`: the interface. Without `--mode`, typed lines go to the root, and only
  in a terminal when no member has a trigger or a startup prompt; a team woken by
  a Discord bot or a timer can run without a terminal
- `--llm <profile>`: override for every creature
- `--session <path>` / `--no-session`: persistence
- `--add <creature>` / `--channel <name>`: add members and channels to the
  recipe's graph for this run

`/channels` lists what the creature you are talking to listens to and can send
to. `--mode tui` and `--mode cli` are the older front ends, see
[CLI multi-creature](cli-multi-creature.md).

## Privileged node (`root:`) pattern

The recipe's `root:` keyword promotes a creature inside the graph to a [privileged node](../concepts/glossary.md#privileged-node). It manages the team from inside, not from outside:

- Auto-listens on every creature channel in its graph.
- Receives the `report_to_root` channel that every other creature is wired to send on.
- Sends on every channel of the graph, as each privileged creature does; it needs no `can_send`.
- Uses the [group tools](../concepts/glossary.md#group-tools) on the whole graph. The other members have the same tools for their own teams.
- Auto-receives a generated "graph awareness" prompt section listing the current creatures, channels, listen / send wiring, and output-wire edges; the section refreshes when the topology changes.
- Is the user-facing interface when a terrarium runs in TUI/CLI mode.

Use a root when you want a single conversational surface; skip it for headless cooperative flows.

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # team-specific delegation prompt
```

kt-biome does not ship a generic `root` creature. Each terrarium owns its own `root:` block and a co-located `prompts/root.md`, so the prompt can name actual team members ("coding → send to `driver`") because it lives next to the team it orchestrates. The framework provides the management toolset and topology awareness automatically.

See [concepts/multi-agent/privileged-node](../concepts/multi-agent/privileged-node.md) for the design rationale.

## Hot-plug at runtime

From the root (via tools) or programmatically through the engine:

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", name="tester",
    )
    # tester lands in its own singleton graph; connect() merges it in.
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

Cross-graph `connect()` merges the two graphs: environments union, attached session stores merge into one (with `parent_session_ids` recording lineage), the new listener gets a `ChannelTrigger` injected. `disconnect()` ends what one creature hears of another; the other listeners of the channel go on hearing it. It may split a graph back apart and copy the parent session into each side. See [`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py).

The joined session keeps the name a person gave one of the two. If they gave none or both, it is called like the session of the creature you pass as `into`; without `into`, like the larger one, then the older one.

Routing operations such as channel wiring, group messaging, and output wiring resolve targets inside the caller's current logical graph. Prefer an exact runtime creature ID. A display or config name is accepted only when it is unique in that graph; ambiguous, stale, and foreign-graph targets are rejected. These operations never merge disconnected graphs implicitly: call `connect()` first with exact endpoints.

The same mutations are available to the creatures inside the graph through the group tools: `group_add_node`, `group_remove_node`, `group_control_node`, `group_channel`, `group_wire`. A creature evolves its own team with them, a privileged node the whole graph. How far a team may grow is limited; see [privileged node](../concepts/multi-agent/privileged-node.md#how-far-a-team-may-grow).

When the new member should know what a creature of the team already knows, let that creature [become two](become-two.md).

Hot-plug is useful for provisioning ad-hoc specialists without restarting. Existing channels pick up the new listener; the new creature receives its channel topology in its system prompt.

## Observer for debugging

Watching a channel takes nothing from it: every listener still gets every message. Programmatic code can subscribe to the engine event stream and filter for channel messages:

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
        print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

On the web page and in ktui, the channel itself shows its traffic live.

## Programmatic terrariums

```python
import asyncio
from kohakuterrarium import Terrarium

async def main():
    engine = await Terrarium.from_recipe("@kt-biome/terrariums/swe_team")
    try:
        # talk to a creature by id
        async for chunk in engine["swe"].chat("Fix the auth bug."):
            print(chunk, end="", flush=True)
    finally:
        await engine.shutdown()

asyncio.run(main())
```

For more patterns (event subscription, hot-plug, solo + recipe coexistence) see [Programmatic Usage](programmatic-usage.md) and the runnable scripts in [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code) (`terrarium_recipe.py`, `terrarium_hotplug.py`).

For management tasks above the runtime engine (packages, active-session handles, saved-session persistence, attach policies, and editor flows), use [`Studio`](studio.md).

## Output wiring

Channels rely on the creature remembering to call `send_channel`. For pipeline edges that are deterministic ("every time the coder finishes, the runner should run what it wrote"), the framework offers an alternative: **output wiring**.

A creature declares in its config where its turn-end output should go. At every turn boundary, the framework emits a `creature_output` `TriggerEvent` into each target's event queue. No `send_channel`, no `ChannelTrigger`, no channel in between.

```yaml
# terrarium.yaml creature block
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # shorthand = {to: runner, with_content: true}
    - { to: root, with_content: false }   # lifecycle ping (metadata only)
  channels:
    listen: [reverts, team_chat]
    can_send: [team_chat]
```

The full entry shape is in [the output wiring section of the configuration reference](../reference/configuration.md#output-wiring). Key properties:

- **`to: <creature-name>`** resolves to another creature in the same terrarium.
- **`to: root`** is a magic-string target that resolves to the privileged node designated by the recipe's `root:` keyword. Useful for lifecycle pings; root sees the event even when it wouldn't be listening to a channel.
- **`with_content: false`** delivers the event with empty `content`, a metadata-only "turn-end happened" signal.
- **`prompt` / `prompt_format`** customise the receiver-side prompt-override text.

### When to wire vs. when to channel

Reach for **output wiring** when:

- The edge is deterministic: one creature's output always goes to the next stage.
- You want lifecycle observability without the creature having to opt in via `send_channel`.
- The pipeline is linear (or a ratchet loop where the loop-back is still unconditional).

Stay on **channels** when:

- The edge is conditional. Reviewer says approve vs. revise; analyzer says keep vs. discard. Wiring can't branch; channels can.
- The traffic is broadcast / status / team-chat: optional, observed by many.
- You want group-chat shape where many creatures may send, any may listen.

Both mechanisms compose freely in one terrarium. [`auto_research`](examples.md) uses wiring for the ratchet edges (ideator → coder → runner → analyzer) and channels for the analyzer's keep-vs-discard decision and for team-chat status.

### How the receiver sees a wiring event

The event lands in the target creature's event queue and takes the same path as any trigger: a busy receiver takes it at its next round boundary, an idle one opens a turn. The receiver tab in the TUI renders the ensuing turn normally (prompt injection, LLM text, tools). Plugins registered on the receiver see the event via the existing `on_event` hook; there is no new plugin API.

### Creatures wired in a circle

Two creatures wired to each other wake each other at every turn end. From the third round on, the
event tells the receiver, and you, that this is a circle and which round it is. A creature that has nothing
left to do ends its turn without a written answer: it is not passed on, and the circle ends. So does one that
repeats its last answer without having done anything. Your next message starts the count anew.

## Position, honestly

Two cooperation mechanisms are enough to cover most teams today: channels (tool + trigger, voluntary) and output wiring (framework-level, automatic). The kt-biome terrariums exercise both: wiring for the deterministic pipeline edges, channels for the conditional branches and group-chat traffic.

What we're still learning is the idiom. The observer panel and TUI rendering of wiring events is thinner than channel-traffic rendering. Conditional edges still need channels because wiring can't branch; a small `when:` filter is something we want to understand through use rather than design up front. Content modes (`last_round` vs. `all_rounds` vs. summary) may become useful for pipelines that want scratch reasoning included; not clear yet. See the [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md) for the full set of open questions.

Prefer **sub-agents** (vertical delegation inside one creature) when a single parent can do the decomposition itself; it's the simpler answer for most "I need context isolation" instincts. Reach for a terrarium when you genuinely want different creatures cooperating and want the individual creatures to stay portable as standalone configs.

## Troubleshooting

- **Team stalls, no messages moving.** Most common cause: the sender relied on `send_channel` and the LLM forgot. Two fixes:
  - Add `output_wiring:` for the deterministic pipeline edge; the framework can't forget.
  - Strengthen the sender's prompt about the channel obligation (for conditional edges that must remain channel-based).
  Open the channel in ktui or on the web page to see the traffic live.
- **Creature doesn't react to a channel message.** Confirm `listen` contains the channel name and the `ChannelTrigger` registered (`/channels` in its conversation prints the wiring). **Reads later** under a message says that the creature has it and reads it with the next ones; `@name` has it read at once.
- **Root can't see what creatures are doing.** The `report_to_root` channel is auto-wired when `root:` is declared, so every creature can already report into it. If you've spawned creatures imperatively, ensure they're in root's graph (cross-graph creates leave them invisible until you `connect()`). For lifecycle pings independent of `send_channel`, add `{to: root, with_content: false}` to `output_wiring`.
- **Wiring target doesn't receive anything.** Check that the target creature exists in the same terrarium and is running. Wiring resolves by creature name (or the magic `root` token); unknown / stopped targets are logged and skipped.
- **Slow startup with many creatures.** Each creature starts its own LLM provider and trigger manager; expect roughly linear startup time.

## See also

- [Creatures](creatures.md): each terrarium entry is a creature.
- [Composition](composition.md): Python-side alternative when you need a small loop, not a full terrarium.
- [Programmatic Usage](programmatic-usage.md): the `Terrarium` engine.
- [Concepts / terrarium](../concepts/multi-agent/terrarium.md): why terrariums look the way they do.
