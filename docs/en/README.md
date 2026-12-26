---
title: KohakuTerrarium Documentation
summary: Home for the concept model, guides, reference, tutorials, and development notes.
tags:
  - overview
  - docs
---

# KohakuTerrarium Documentation

KohakuTerrarium is a framework for building real agents, not just LLM wrappers.

It is layered. The first-class abstraction is the **creature**: a standalone agent with its own controller, tools, sub-agents, triggers, prompts, and I/O. A creature runs by itself, inherits from another creature, or ships inside a package. A **terrarium** is the runtime engine that hosts creatures: a solo creature is a one-creature graph, a team is a connected graph wired by channels, and the engine owns the topology, session, and hot-plug bookkeeping that follows graph changes. **Studio** is the management framework above the engine: package catalog, identity (LLM profiles, API keys, MCP), active session lifecycle, saved-session persistence, attach streams, and workspace editors. The web dashboard, desktop app, and `kt` CLI are all adapters over Studio. Everything is Python; you can embed any layer in your own code.

These docs are split into four stacks: tutorials (guided), guides (task-oriented), concepts (mental models), and reference (exhaustive lookup). Pick whichever matches where you are.

## Pick a path

| You are... | Start here |
|---|---|
| **Evaluating the project** | [Getting Started](guides/getting-started.md) · [What is an agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **Operating the CLI / dashboard** | [Getting Started](guides/getting-started.md) · [Serving](guides/serving.md) · [CLI Reference](reference/cli.md) |
| **Building a creature** | [Creatures](guides/creatures.md) · [Configuration](guides/configuration.md) · [Custom Modules](guides/custom-modules.md) |
| **Embedding in Python** | [Programmatic Usage](guides/programmatic-usage.md) · [Composition](guides/composition.md) · [Python API](reference/python.md) |
| **Contributing to the framework** | [Development](dev/README.md) · [Framework Internals](dev/internals.md) · [Testing](dev/testing.md) |

## Documentation structure

### Tutorials

Step-by-step learning paths.

- [Start here](tutorials/start-here.md)
- [A creature from scratch](tutorials/creature-from-scratch.md)
- [Where a behaviour belongs](tutorials/thinking-in-modules.md)
- [First trigger](tutorials/first-trigger.md)
- [First Creature](tutorials/first-creature.md)
- [First Terrarium](tutorials/first-terrarium.md)
- [First Python Embedding](tutorials/first-python-embedding.md)
- [First Custom Tool](tutorials/first-custom-tool.md)
- [First Plugin](tutorials/first-plugin.md)
- [First Package](tutorials/first-package.md)
- [First Package in Studio](tutorials/first-package-in-studio.md)
- [Share a package](tutorials/sharing-a-package.md)
- [Locking down your host](tutorials/locking-down-your-host.md)

### Guides

Task-oriented docs: "how do I do X". The full list is in [Guides](guides/README.md).

**First steps**

- [Getting Started](guides/getting-started.md): install, authenticate, run your first creature, resume, and open the web UI.
- [Models and keys](guides/models-and-keys.md): connect a provider, store a key or sign in, choose the model.
- [Asking before changes](guides/asking-before-changes.md): whether creatures ask before they run a command or change a file.
- [Working on a server or in a container](guides/work-elsewhere.md): a creature here, its commands and files over SSH, in a container, or on a machine that connects to KT.
- [Settings of the app](guides/settings.md): theme, language, notifications, log files, folders, and what is open to others.
- [Back up and move](guides/back-up-and-move.md): copy KT, a new computer, folders that are somewhere else now.
- [Cost](guides/cost.md): what a session spends, and how to spend less.
- [Terminal interface](guides/ktui.md): the pages, keys and commands of ktui.
- [Terminal commands](guides/terminal-commands.md): install with one line, `kt` and its launcher, sessions that outlive the terminal.
- [KT in scripts](guides/scripts.md): one task from a shell script, CI, cron or PowerShell, its answer and exit code.
- [Desktop app](guides/desktop-app.md): the installed app and `kt app`, the terminal command, how the local server is protected, first-run approval.
- [VS Code](guides/vscode.md): your creatures beside your code, installed and started from the editor.
- [Canvas](guides/canvas.md): see, compare and keep the pages, documents, code and images your creatures make.
- [Proposals](guides/proposals.md): answer what creatures ask, look at what they hand in and say what to change.
- [Stickers](guides/stickers.md): send them, let a Gems answer with one, and make a pack of your own.
- [Voice](guides/voice.md): speak into the message box, with a model of your own computer if you like, and have answers read aloud.
- [Sessions](guides/sessions.md): `.kohakutr` files, resume, compaction.
- [History search](guides/history-search.md): embedding providers, FTS and vector search, `search_history` tool.

**Creatures that work on their own**

- [Gems](guides/gems.md): creatures that look after your whole KT and wake by themselves.
- [Drives and /goal](guides/goal.md): a piece of work a creature keeps at over many turns until its goal is reached.
- [Computer use](guides/computer-use.md): a screen of their own for creatures, in Docker, in WSL or beside yours on Linux.
- [Browser](guides/browser.md): the `browser` plugin: a real Chromium, its six tools, network policy, sandbox and permgate.
- [Connect Claude Code, Codex, agy and others](guides/connect-agents.md): have KT start one in a team, let it come into a session, or let it manage KT; which one when.
- [Symbionts](guides/symbionts.md): invite Claude Code, Codex or another agent outside KT into a session, or let it manage the whole KT, with `kt-link`.
- [External creatures](guides/external-creatures.md): run an external agent harness as a creature; interfaces, host services, backend binding.

**From other devices and on servers**

- [Use from outside](guides/use-from-outside.md): your KT on your phone, paired with a QR code.
- [Serving](guides/serving.md): `kt web`, `kt app`, the `kt serve` daemon.
- [Authentication](guides/authentication.md): host token, admin token, and user accounts.
- [Laboratory](guides/laboratory.md): multi-node deployments: `kt serve start --mode lab-host` + `kt lab-client`, per-worker credentials, multi-node terrariums, cluster resume.
- [Docker deployment](guides/deployment-docker.md): three compose recipes (AIO, host + workers, distributed) using the official GHCR images.
- [systemd deployment](guides/deployment-systemd.md): install as a hardened systemd service via `kt service install`.
- [Reverse-proxy deployment](guides/deployment-reverse-proxy.md): nginx and Cloudflare Tunnel patterns for TLS termination.

**Build your own**

- [Raise a creature](guides/raising-creatures.md): say in Studio what a creature shall do, try it, say what was wrong, run it.
- [Creatures](guides/creatures.md): anatomy, inheritance, prompt files, tool/subagent wiring, packaging.
- [Terrariums](guides/terrariums.md): the runtime engine for solo and multi-creature graphs.
- [Configuration](guides/configuration.md): task-oriented "how do I configure X" recipes.
- [Custom Modules](guides/custom-modules.md): writing tools, inputs, outputs, triggers, sub-agents.
- [Plugins](guides/plugins.md): lifecycle hooks and prompt contributions.
- [Sub-agents](guides/sub-agents.md): builtin and inline specialists, runtime budget plugins, and auto-compaction.
- [MCP](guides/mcp.md): registering MCP servers per-agent or globally.
- [Packages](guides/packages.md): `kohaku.yaml` manifests, install modes, publishing.
- [UI extensions](guides/ui-extensions.md): package-owned settings/overlays, owner RPC, shared controls and observed session work.

**From Python**

- [Programmatic Usage](guides/programmatic-usage.md): embedding `Terrarium`, `Studio`, `Creature`, and lower-level `Agent` objects.
- [Composition](guides/composition.md): `>>`, `&`, `|`, `*` pipelines from Python.
- [Studio](guides/studio.md): the management layer for catalog, identity, sessions, persistence, attach, and editors.
- [Programmatic Drive](guides/programmatic-drive.md): the runtime behind long-lasting work, from Python: create/administer Drives, propose completion, sidecar persistence, resume.
- [Examples](guides/examples.md): what every folder under `examples/` demonstrates.

### Concepts

Mental models: why things are the way they are. The concept docs teach the model, not the field list; they assume you want to understand, not just configure.

- [Overview](concepts/README.md)
- [Foundations](concepts/foundations/README.md)
- [Modules](concepts/modules/README.md): controller, input, trigger, tool, sub-agent, output, channel, plugin, memory, session.
- [Multi-agent](concepts/multi-agent/README.md): terrariums, privileged nodes, channel topology, dynamic graph.
- [Python-native](concepts/python-native/README.md): agents as Python values, composition algebra.
- [Patterns](concepts/patterns.md): agent-inside-plugin, agent-inside-tool, and related uses.
- [Boundaries](concepts/boundaries.md): when to ignore the abstraction, when the framework doesn't fit.
- [Implementation notes](concepts/impl-notes/README.md): stream parsing, prompt aggregation, and other internals.

### Reference

Exhaustive lookup.

- [CLI Reference](reference/cli.md): every `kt` command and flag.
- [Configuration Reference](reference/configuration.md): every config field, type, and default.
- [HTTP API](reference/http.md): REST and WebSocket endpoints.
- [Python API](reference/python.md): classes, methods, and protocols.
- [Built-ins Catalog](reference/builtins.md): every shipped tool, sub-agent, I/O module.
- [Built-in Plugins](reference/builtin-plugins.md): sandbox, budget, permgate, compact.auto reference.
- [Plugin Hooks](reference/plugin-hooks.md): every hook signature.

### Development

For contributors to the framework itself.

- [Development home](dev/README.md)
- [Testing](dev/testing.md)
- [Framework Internals](dev/internals.md)
- [Frontend Architecture](dev/frontend.md)

## Codebase map

The source is organized by runtime subsystem, not by reader intent. Package-local `README.md` files in each subpackage explain internal responsibilities and dependency direction.

```
src/kohakuterrarium/
  core/             Agent runtime, controller, executor, events, environment
  bootstrap/        Initialization factories for LLM, tools, I/O, triggers
  cli/              CLI command handlers (UI tier over Studio services)
  packages/         Low-tier package install, manifest, @pkg resolution helpers
  terrarium/        Runtime engine: creatures, graph topology, channels, hot-plug
  studio/           Management layer: catalog, identity, sessions, persistence, attach, editors
  builtins/         Built-in tools, sub-agents, I/O modules, TUI, user commands
  builtin_skills/   Markdown skill manifests for on-demand tool and sub-agent docs
  session/          Session store, migrations, history search, embeddings
  serving/          Web / desktop launch helpers
  api/              FastAPI HTTP and WebSocket adapters over Studio + Terrarium
  modules/          Protocols for tools, inputs, outputs, triggers, sub-agents
  llm/              LLM providers, profiles, API key management
  parsing/          Tool-call parsing and streaming
  prompt/           Prompt assembly, aggregation, plugins, skill loading
  testing/          Test infrastructure

src/kohakuterrarium-frontend/   Vue web frontend
kt-biome (separate repo)     Showcase package: creatures, terrariums, plugins
examples/                       Runnable examples
docs/                           This tree
```

## What the docs promise

- **Guides** tell you how to do X.
- **Concepts** tell you why X works that way.
- **Reference** tells you every X exists.
- **Tutorials** walk you from zero to a first working X.

If a page says "comprehensive", "powerful", or "seamless", it's probably out of date. File a PR.
