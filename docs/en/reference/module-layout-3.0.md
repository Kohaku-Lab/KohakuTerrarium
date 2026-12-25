---
title: Module layout in 3.0
summary: Where modules moved in 3.0 and how to update imports in plugins, tools and packages.
tags:
  - reference
  - migration
---

# Module layout in 3.0

Release 3.0 sorts `src/kohakuterrarium/` by layers: a package imports its own
layer and those below it ([dependency graph](../dev/dependency-graph.md)). Three
packages are new: `terminal/` (the interfaces in a terminal), `machines/` (what
runs at both ends of the line between machines) and `hosting/` (KT on this
computer). A module of 2.2 that is somewhere
else is still found by its old path: the import gives the very same thing, and
the log names the new path once. Change it when you next work on the package.

## What stays

What packages are written against keeps its path: `modules.*`,
`builtins.tool_catalog`, `builtins.tools.*` except `send_message`,
`builtins.inputs`, `builtins.outputs`, `bootstrap.*`, `core.events`,
`core.termination`, `llm.*` providers, `utils.logging`, `utils.config_dir`,
`utils.refusal`, `testing.*`, and everything that `kohakuterrarium` itself
exports.

Saved sessions, drives and settings name no module that moved. A config of
your own that names a class of KT with `module:` works with the old path too.

## Paths that changed

| Before | After |
|---|---|
| `builtins.cli_rich`, `builtins.tui`, `builtins.ktui` | `terminal.rich`, `terminal.textual`, `terminal.ktui` |
| `terrarium.engine.cli` | `terminal.launch` |
| `cli.select`, `cli.picker` | `terminal.select` |
| `laboratory.adapters` | `machines.answers` |
| `serving.process_metrics` | `hosting.process_metrics` |
| `cli.shims`, `cli.version` | `hosting.installs.shims`, `hosting.installs.version` |
| `core.conversation.{continuation,media,snapshot,source}` | `session.conversation.*` |
| `core.agent.history.message_history` | `session.conversation.message_history` |
| `core.mcp_registry` | `core.config.mcp_servers` |
| `core.{event_inbox,pending_input}` | `core.incoming.{inbox,pending}` |
| `llm.tools.build` | `core.tools.schemas` |
| `session.store.records.artifacts` | `llm.media.stored` |
| `terrarium.creature.host_resources`, `terrarium.creature.ids` | `core.host_resources`, `session.creature_ids` |
| `builtins.plugins.goal` | `terrarium.drive.goal_plugin` |
| `builtins.tools.send_message` | `terrarium.tools.send_message` |
| `builtins.user_commands.{drives,spawn}` | `terrarium.commands.{drives,spawn}` |
| `studio.sessions.drives.drives` | `terrarium.drive.service.calls` |
| `studio.persistence.{artifacts,resume}` | `studio.persistence.artifacts.folder`, `.resume.resume` |
| `utils.timeouts`, `utils.interpreter` | `utils.timing.timeouts`, `utils.process.interpreter` |
| `modules.sandbox.host_api` | `utils.network.host_api` |

All paths are relative to `kohakuterrarium`. The whole table is
[`utils/former/places.json`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/utils/former/places.json).
For anything that is not in it, search for the name of the class or function
below `src/kohakuterrarium/`.

A package for 3.0 says so with `framework: ">=3.0.0,<4.0.0"` in `kohaku.yaml` and
`kohakuterrarium>=3.0.0` in its dependencies.

## Changed behaviour

- `SubAgentManager` takes `init_plugins`, the function that loads the plugins of
  its sub-agents. An agent passes it; code that makes a manager itself passes
  `kohakuterrarium.bootstrap.plugins.init_plugins` if a sub-agent has plugins.
- `/drives`, `/spawn` and `/unsent` are offered where an engine runs. An `Agent`
  built without one does not have them.
- An output module that writes nowhere says so with the property `discards`.
