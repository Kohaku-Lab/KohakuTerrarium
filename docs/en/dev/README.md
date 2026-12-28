---
title: Development
summary: Contributor-facing docs. Internals, dep graph, frontend, and the test strategy.
tags:
  - dev
  - overview
---

# Development

For everybody who changes KohakuTerrarium itself: how it is built, tested and kept in order.

## Contributing workflow

See the top-level [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md) for setup,
branch conventions, and PR flow. Read [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)
before touching code; it encodes the architecture rules (creature and
terrarium, the controller that hands work out, tools that run while the model
writes) and the style conventions (modern type hints, no in-function
imports, logging instead of `print`).

## In this section

- [Architecture](internals.md): implementation-level map of the
  runtime flows. Read alongside `src/kohakuterrarium/`.
- [Testing](testing.md): three-tier discipline (unit / integration /
  e2e), audit loop, the `ScriptedLLM` / `TestAgentBuilder` harness,
  and the multi-node test patterns (`RealLabWorker`).
- [Dependency rules](dependency-graph.md): the leaf-first import
  discipline and how to verify with `scripts/dep_graph.py`.
- [Frontend](frontend.md): Vue 3 dashboard, panel registration,
  WebSocket contracts.
- [What waits for the user](what-waits.md): the one state behind
  every sign of an open question, on the page, in ktui and outside.
- [Creatures that work elsewhere](hypha.md): how tools run at another place, and what to look at when you
  add one or read a working folder.
- [Languages](languages.md): the words of each language and where the
  texts are.
- [Tauri source development](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/packaging/desktop/DEVELOPMENT.md):
  check local Python and Vite changes in the real desktop window.

## When to read what

- Just landed? Start with [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md),
  then skim [internals.md](internals.md) top-to-bottom.
- Adding a tool, trigger, or module? Read the relevant concept doc
  under [../concepts/modules/](../concepts/modules/README.md) first.
  The concepts explain *why*; this section explains *where*.
- Changing the agent lifecycle or the controller loop? Read
  [internals.md §Agent runtime](internals.md#1-agent-runtime) and the
  impl-notes, especially
  [non-blocking-compaction](../concepts/impl-notes/non-blocking-compaction.md)
  and [stream-parser](../concepts/impl-notes/stream-parser.md).
- Touching persistence? Read
  [session-persistence](../concepts/impl-notes/session-persistence.md)
  before the code.

## Code-near docs

Every package under `src/kohakuterrarium/` has its own `README.md`
covering what it contains. Those are the most accurate description
of "what actually lives here." Use them together with this section.
