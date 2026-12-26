---
title: Patterns
summary: Recipes that fall out of combining existing modules. Group chat, smart guards, adaptive watchers, output wiring.
tags:
  - concepts
  - patterns
---

# Patterns

None of the patterns on this page required a new framework feature.
They fall out of combining modules that already exist. Every one of
them is a shape you can build today from the six modules, channels,
plugins, and the Python-native substrate.

Use this page as a catalogue, or as proof that the abstractions were
worth keeping small.

## 1. Group chat via tool + trigger

**Shape.** Every creature of a [graph](glossary.md#graph) listens on the
same channel, and the ones that may speak have it in `can_send`. When one
of them calls `send_channel`, each other listener wakes up with a
`channel_message` event.

**Why it works.** The channel is a broadcast: every listener gets every
message, and none of them takes it away from another. The tool sends, a
`ChannelTrigger` on each listener receives, and neither knows about the
other. `listen:` puts the trigger there, and every creature of an engine
already has `send_channel`.

**Use when.** The decision to speak is conditional (approve vs. revise,
answer vs. stay silent), or more than one creature has to hear the same
message.

**Minimal config.**

```yaml
# terrarium.yaml
terrarium:
  name: chat_room
  creatures:
    - name: writer
      base_config: "@kt-biome/creatures/general"
      channels:
        listen:   [chat]
        can_send: [chat]
    - name: reviewer
      base_config: "@kt-biome/creatures/general"
      channels:
        listen:   [chat]
        can_send: [chat]
  channels:
    chat: "Where everybody talks"
```

What a creature writes in its own answer stays in its own chat. Only
`send_channel` puts a message in the channel.

## 1b. Deterministic pipeline edge via output wiring

**Shape.** A creature declares `output_wiring:` in its config, naming
one or more target creatures. At each turn-end, the framework emits a
`creature_output` `TriggerEvent` into every target's event queue,
carrying the creature's final-round assistant text (or just a
lifecycle ping if `with_content: false`).

**Why it works.** The wiring lives at the framework level: no tool
call on the sender, no trigger subscription on the receiver, no
channel in between. The target sees the event through the same
`agent._process_event` path it already uses for user input, timer
fires, and channel messages.

**Use when.** The pipeline edge is deterministic: "every time A
finishes a turn, B gets the output." Reviewer / navigator roles, or
analyzer decisions that branch on content, stay on pattern 1
(channels) because wiring can't conditionally fire.

**Minimal config.**

```yaml
# terrarium.yaml creature block
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # shorthand
    - { to: root, with_content: false }   # lifecycle ping
```

**Contrast.** Channels require the LLM to remember to send; wiring
fires regardless of what the LLM does. Both mechanisms coexist freely
in one terrarium; [`auto_research`](../guides/examples.md) uses wiring for the
ratchet edges (ideator → coder → runner → analyzer) and channels for
the analyzer's keep-vs-discard decision and for team-chat status.

## 2. Smart guard via agent-in-plugin

**Shape.** A lifecycle plugin hooks `pre_tool_execute`. Its
implementation runs a small nested `Agent` that reviews the proposed
tool call and returns `allow` / `deny` / `rewrite`. The plugin
returns the rewritten args or raises `PluginBlockError` accordingly.

**Why it works.** Plugins are Python; agents are Python. A plugin can
call an agent just like it can call any async function.

**Use when.** You need policy-based gating that is itself non-trivial:
too complex for a static rule, too domain-specific for a one-size
solution.

## 3. Seamless memory via agent-in-plugin

**Shape.** A `pre_llm_call` plugin runs a tiny retrieval agent. The
retrieval agent searches the session store (or an external vector
DB) for events relevant to the current context, summarises hits, and
adds them behind the newest message. The outer creature's prompt
quietly gets richer without any tool call.

**Why it works.** The creature never has to decide "should I retrieve
something now"; the plugin always does, and the LLM sees the result
in every turn.

**Use when.** RAG-style memory is useful but you do not want the
main agent to spend tool budget on it.

## 4. Adaptive watcher via agent-in-trigger

**Shape.** A custom trigger whose `wait_for_trigger()` body runs a small judging
agent on a timer. The agent inspects the current world state and
returns a `fire / don't fire` decision. If it fires, an event goes
to the outer creature.

**Why it works.** Triggers are just async generators of events. What
the generator looks at is up to you, and "an embedded mini-agent" is
one legal option.

**Use when.** A fixed interval is too coarse, a fixed rule is too
brittle, but a full LLM turn per-tick is affordable.

## 5. Tool-as-state-bus

**Shape.** Two creatures cooperating in a terrarium both use the
shared environment's channels as a rendezvous: one
writes a `tasks_done: 3` record; the other polls it. Or, outside a
terrarium, they have the same `session_key` and with it one `memory`.

**Why it works.** Sessions and environments already have KV storage.
Tools expose them to the LLM.

**Use when.** You need coarse-grained coordination without imposing a
message-passing protocol.

## 6. Mixed-axis multi-agent

**Shape.** A terrarium whose root (or whose creatures) themselves
use sub-agents internally. Horizontal at the top level; vertical per
creature.

**Why it works.** Sub-agents and terrariums are orthogonal. Nothing in
the framework forbids using both.

**Use when.** The team has roles, and some roles internally benefit
from decomposition (plan → implement → review) that does not need to
be visible as separate creatures.

## 7. Inline control via framework commands

**Shape.** Inside a turn, the controller emits small inline directives that talk to the framework: the `info` command loads a tool's full docs on demand, `read_job` reads partial output from a running background tool, `jobs` lists pending work, `wait` blocks on a stateful sub-agent. The answer is put into the message right after the command; when the message ends there, the model goes on with it in the same turn.

This is for the text formats of `tool_format`; in the bracket form, a command call looks like `[/info]tool_name[info/]`.

**Why it works.** Framework commands are a parser-level affordance,
not tools. They cost nothing to invoke.

**Use when.** You want the LLM to inspect its own state mid-turn
without burning a tool slot on it.

## Not a closed set

The point of this page is not the patterns themselves. It is that
small, composable modules produce useful shapes you do not have to
hard-code. If a pattern here is close to what you need, the tweak
probably fits within the same building blocks. If you invent a new
one, open a PR against this file.

## See also

- [Agent as a Python object](python-native/agent-as-python-object.md):
  the property that makes 2–4 possible.
- [Tool](modules/tool.md), [Trigger](modules/trigger.md),
  [Channel](modules/channel.md), [Plugin](modules/plugin.md): the
  building blocks these patterns combine.
- [Boundaries](boundaries.md): the abstraction is a default, not a
  law; patterns sometimes cross the default intentionally.
