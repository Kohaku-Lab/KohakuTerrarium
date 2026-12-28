---
title: Concepts
summary: Mental models for creatures, terrariums, channels, triggers, plugins, and the compose algebra.
tags:
  - concepts
  - overview
---

# Concepts

How KT is thought out: what a creature is made of, how several of them form a graph that changes while it
runs, how a session is kept, and how all of it is ordinary Python. Read here when you build something of your own or
want to know why a thing behaves as it does.

How to do a task is in the [guides](../guides/README.md); names, fields and signatures are in the
[reference](../reference/README.md).

## Reading paths

You do not have to read these in order. Pick the path that matches why
you are here.

### Evaluator (20 minutes)

You want to know what this framework is and whether it's for you.

1. [Why KohakuTerrarium](foundations/why-kohakuterrarium.md)
2. [What is an agent](foundations/what-is-an-agent.md)
3. [Composing an agent](foundations/composing-an-agent.md)
4. [Boundaries](boundaries.md)

### Builder (1 hour)

You want to build a creature that is not in `kt-biome`.

1. Evaluator path above
2. [Modules overview](modules/README.md) → read each module doc as needed
3. [Agent as a Python object](python-native/agent-as-python-object.md)
4. [Patterns](patterns.md)
5. [Composition algebra](python-native/composition-algebra.md) *(if you want to glue agents together programmatically)*

### Multi-agent user

You want to run a team of creatures.

1. Start from the builder path.
2. [Multi-agent overview](multi-agent/README.md)
3. [Terrarium](multi-agent/terrarium.md)
4. [Privileged node](multi-agent/privileged-node.md)
5. [Dynamic graph](multi-agent/dynamic-graph.md) *(when the team
   shape changes at runtime)*
6. [Channel](modules/channel.md) *(the primitive they rely on)*
7. [Drive](multi-agent/drive.md) *(optional durable commitments the
   engine delivers as events)*

### Embedding / dashboard builder

You want to host KohakuTerrarium from your own Python process, service,
or UI.

1. [Terrarium](multi-agent/terrarium.md): the runtime engine and graph model.
2. [Studio](studio.md): the management layer above the engine.
3. [Agent as a Python object](python-native/agent-as-python-object.md): the lower-level creature internals.
4. [Session and environment](modules/session-and-environment.md): private creature state vs graph-shared state.

### Multi-machine deployment

You want creatures running on a different box than the dashboard
(GPU server, sandbox VM, cloud node).

1. [Terrarium](multi-agent/terrarium.md): the engine the Lab wraps.
2. [Studio](studio.md): the management surface the Lab keeps
   identical between standalone and multi-node.
3. [Laboratory](laboratory.md): wire protocol, session sync,
   resume, identity model.
4. Operator playbook: [guides/laboratory.md](../guides/laboratory.md).

### Contributor / deep read

You want to change the framework itself.

1. Everything in foundations.
2. Every module doc.
3. Every impl-note in [impl-notes/](impl-notes/README.md).
4. Then [`dev/internals.md`](../dev/internals.md) in the dev section.

## Structure

```
concepts/
├── foundations/         Why this exists; what an agent is; how one is composed.
├── modules/             One doc per module of a creature.
├── python-native/       Agents as Python values; composition algebra.
├── multi-agent/         Terrarium engine + privileged nodes + dynamic graph.
├── studio.md            The management layer above Terrarium.
├── laboratory.md        The network layer that spans multiple machines.
├── impl-notes/          Specific implementation choices worth teaching.
├── patterns.md          What emerges from combining modules.
├── boundaries.md        The abstraction is a default, not a law.
└── glossary.md          Plain-English one-paragraph definitions.
```

If a term stops you mid-read, the [glossary](glossary.md) is the
fastest lookup.

Each page derives its part from a need, and closes with *don't be bounded*: no module is mandatory. What comes next is
in the [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md).

## See also

- [Guides](../guides/README.md): task-oriented how-tos.
- [Reference](../reference/README.md): exhaustive lookup for commands, APIs, fields.
- [Development](../dev/README.md): contributor-facing internals.
