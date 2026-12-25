---
title: Session & environment
summary: Per-creature private state (session) vs. terrarium-shared state (environment) and how they interact.
tags:
  - concepts
  - module
  - session
  - environment
---

# Session and environment

## What it is

Two levels of state:

- **Session**: private to one creature. Holds the creature's
  memory, private channels, TUI reference, job store, and any
  custom extras.
- **Environment**: shared across a whole run (specifically, a whole
  terrarium). Holds the shared channel registry and a small
  custom-context dict.

A standalone creature has a session. A terrarium has an environment
and one session per creature.

## Why it exists

In a multi-agent system, the wrong default is "everything is shared."
If every creature can write every other creature's memory, you
have built Global Mutable State with extra steps. Debugging becomes
impossible.

The framework's default is the reverse: **private by default, shared
by opt-in**. A creature keeps its own state unless it explicitly sends
to a shared channel. The terrarium is the only thing that sees all the
creatures; the creatures see only their own session and the shared
channels they asked to listen on.

## How we define it

```
Environment (optional, one per terrarium)
├── shared_channels  (ChannelRegistry)
├── context          (dict, user-defined)
└── <no private state here>

Session (one per creature)
├── scratchpad       (the memory: named notes, private)
├── channels         (private ChannelRegistry; may be aliased to shared)
├── tui              (TUI reference, when applicable)
├── extra            (dict, user-defined)
└── key              (session identifier)
```

Rules:

- A creature only has one session.
- An environment is shared across creatures. A standalone creature
  can skip it.
- Shared channels live on the environment. A creature opts in by
  adding a `ChannelTrigger` for a given channel name.
- The memory is private to its creature, except for notes it gives its team.

## How we implement it

`core/session.py` defines `Session` and helpers for fetching/creating
sessions by key. `core/environment.py` defines `Environment`. The
`Terrarium` engine creates one environment per graph and attaches the
appropriate session store to each hosted creature.

The `memory` builtin tool reads and writes the current creature's
notes, which `session.scratchpad` holds. The `send_message` tool picks the right channel
registry (private first, then shared).

## What you can therefore do

- **Private cross-turn memory.** Each creature uses its memory as
  a working notebook; nothing leaks.
- **Shared rendezvous.** Two creatures that both listen on a shared
  channel can coordinate without knowing each other's internals.
- **Session as state bus for one creature.** Cooperating tools inside
  one creature can meet in `session.scratchpad`, a key-value store.
- **Environment-scoped custom context.** An HTTP app that drives a
  terrarium can stash user-identity / request-id on the environment's
  `context` dict and let plugins pick it up.

## Don't be bounded

Standalone creatures do not need environments. Trigger-only creatures
do not strictly need a memory. The framework enforces the
private/shared split only where it matters; it is happy to treat a
single-creature session as the only state.

## See also

- [Channel](channel.md): the opt-in sharing primitive.
- [Drive](../multi-agent/drive.md): the durable-commitment runtime
  resource that persists beside a session (in its own sidecar file).
- [Multi-agent / terrarium](../multi-agent/terrarium.md): where environments matter.
- [impl-notes/session-persistence](../impl-notes/session-persistence.md): how session state actually lives on disk.
