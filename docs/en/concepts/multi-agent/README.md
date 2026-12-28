---
title: Multi-agent
summary: Two axes, vertical (sub-agents) and horizontal (terrarium + channels + output wiring), and when to pick which.
tags:
  - concepts
  - multi-agent
  - overview
---

# Multi-agent

Agents work together in two ways in KohakuTerrarium. One creature sends out **sub-agents** and gets
answers back; or several **creatures** stand side by side as equals and talk. Both can be mixed.

## Vertical (monolithic)

```
      Main creature
       /   |   \
    sub   sub   sub
    (plan)(impl)(review)
```

A single main creature dispatches sub-agents. Each sub-agent has its
own context and its own prompt. Result: one conversation the user
sees, many specialist conversations the parent hides.

This is what Claude Code, OpenClaw, Oh-My-Opencode, and most modern
coding agents do.

- **When to use:** you have a task that naturally decomposes into
  phases, and you want to isolate context.
- **What KT gives you:** sub-agents are native. Configure them in
  `subagents[]`, call them by name. See [sub-agent](../modules/sub-agent.md).

## Horizontal (modular)

```
   +-- creature_a -------+      +-- creature_b -------+
   |     (spec agent)    | <==> |     (another spec)  |
   +---------------------+      +---------------------+
              shared channels + runtime
```

Several independent specialist creatures running side-by-side, each
with its own design. They talk through channels.

This is what CrewAI, AutoGen, and MetaGPT target.

- **When to use:** the task fits an explicit multi-role workflow, and
  the roles are genuinely different agents (different prompts, tools,
  models), not just different sub-tasks of one agent.
- **What KT gives you:** [terrariums](terrarium.md). A terrarium is
  the runtime engine that hosts creatures, owns the channel graph,
  and handles topology + session bookkeeping when the graph changes.
  It runs no LLM of its own; the reasoning lives in the creatures
  inside it.

## Rule of thumb

**Start with vertical.** Most "I need multi-agent" instincts are
actually "I need context isolation" or "I need a specialist prompt,"
both of which are solved by sub-agents.

Reach for a terrarium when you genuinely want *different creatures*
cooperating, and when the workflow is stable enough to be expressed as
a topology.

<a id="position-honestly"></a>

## How creatures of a team pass work on

- **Channels** for what depends on a decision, and for talk that several should hear: a creature sends when and where it
  sees fit.
- **Output wiring** for what always goes the same way: the end of a turn is handed to the next creature, without
  the model having to remember it.
- **A direct message** (`group_send`) from one creature to another.

kt-biome's teams `swe_team`, `deep_research` and `adaptive_team` show them together.

## Runtime resources: session, channel, drive

The engine owns a small set of runtime resources — mechanics it
coordinates without ever reasoning. A creature supplies the meaning;
the engine supplies identity, persistence, and delivery.

| Resource | Engine owns | Creature / app supplies |
|---|---|---|
| [Session](../modules/session-and-environment.md) | durable history, attachment, merge/split lineage | what remembered content means |
| [Channel](../modules/channel.md) | identity, wiring, broadcast delivery | what messages mean and whether to act |
| [Drive](drive.md) | identity, assignment, readiness, durable delivery, recovery | what the commitment means and how to pursue it |

A Drive is a durable, assignable commitment the engine delivers as
ordinary events. A creature is fully valid with zero Drives.

## What's in this section

- [Terrarium](terrarium.md): the runtime engine for horizontal
  multi-creature graphs.
- [Privileged node](privileged-node.md): a creature whose
  group tools act on the whole graph; the `root:` recipe keyword promotes
  one to privileged.
- [Dynamic graph](dynamic-graph.md): auto-merge / auto-split, the
  in-graph "graph editor", and what a resume rebuilds.
- [Drive](drive.md): the optional durable-commitment runtime resource
  beside session and channel; at-least-once delivery, ownership
  boundary, and registration enablement.

## See also

- [Sub-agent](../modules/sub-agent.md): the vertical primitive.
- [Channel](../modules/channel.md): the substrate both terrariums and
  some sub-agent patterns rely on.
