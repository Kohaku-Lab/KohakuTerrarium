---
title: KohakuTerrarium Documentation
summary: Everything about KohakuTerrarium, by what you want to do.
tags:
  - overview
  - docs
---

# KohakuTerrarium Documentation

KohakuTerrarium runs agents: one that works in your folder, a team that talks in a shared room, or one that looks after things while you are away. You
use them in the page, in an app, in the terminal, in your editor and from your phone.

<img class="when-light" src="pictures/chat-window-light.webp#gh-light-mode-only" alt="A session of KT: the list at the left, a conversation in the middle" width="800">
<img class="when-dark" src="pictures/chat-window-dark.webp#gh-dark-mode-only" alt="A session of KT: the list at the left, a conversation in the middle" width="800">

**[What is in KT](whats-in-kt.md)** lists everything there is on one page, with what is new in 3.0.

## What do you want to do?

| You want to | Start here |
|---|---|
| Install it and see a first result | [Getting started](guides/getting-started.md) |
| Find your way in the page and the app | [Find your way around](guides/interface.md) · [A conversation](guides/conversation.md) · [What waits for you](guides/proposals.md) |
| Have several creatures work together | [Terrariums](guides/terrariums.md) · [The graph](guides/graph.md) · [Channel rooms](guides/channel-rooms.md) |
| Bring Claude Code, Codex or agy in | [Connect agents](guides/connect-agents.md) |
| Have something looked after without you | [Gems](guides/gems.md) · [Drives and /goal](guides/goal.md) |
| Make a creature of your own | [Studio](guides/raising-creatures.md) · [First creature by hand](tutorials/first-creature.md) |
| Use it from your phone, or put it on a server | [Use from outside](guides/use-from-outside.md) · [Serving](guides/serving.md) · [Where KT runs](guides/where-it-runs.md) |
| Work in the terminal | [The terminal interface](guides/ktui.md) · [Every command](reference/cli.md) |
| Use it in a Python program | [Programmatic usage](guides/programmatic-usage.md) · [Python API](reference/python.md) |
| Work on KT itself | [Development](dev/README.md) · [Internals](dev/internals.md) · [Testing](dev/testing.md) |

## The words

| Word | What it is |
|---|---|
| **Creature** | One agent: a model with instructions, tools, sub-agents and what wakes it |
| **Terrarium** | Where creatures live. Those that are connected are a team, drawn as a graph |
| **Channel** | A room in which every listener reads what is sent |
| **Session** | What one creature or team said, did and spent, in one file |
| **Pearl** | A page, document, picture or video a creature made |
| **Gems** | A creature that looks after your KT and wakes by itself |
| **Studio** | Where you make creatures |

More in the [glossary](concepts/glossary.md).

## Guides

How to do one thing. With a line about each: [Guides](guides/README.md).

- **First steps**: [Getting started](guides/getting-started.md) · [Install and set up, every way](guides/setting-up.md) · [Where KT runs](guides/where-it-runs.md) · [Models and keys](guides/models-and-keys.md) · [Asking before changes](guides/asking-before-changes.md) · [From 2.2 to 3.0](guides/from-2-to-3.md)
- **The page and the app**: [Find your way around](guides/interface.md) · [A conversation](guides/conversation.md) · [Give a creature files](guides/giving-files.md) · [Voice](guides/voice.md) · [Stickers](guides/stickers.md) · [Channel rooms](guides/channel-rooms.md) · [The graph](guides/graph.md) · [The workspace](guides/workspace.md) · [The terminal in the page](guides/terminal-in-the-page.md) · [What waits for you](guides/proposals.md) · [Canvas and Pearls](guides/canvas.md) · [Studio: raise a creature](guides/raising-creatures.md) · [Inspector and saved sessions](guides/inspector.md) · [KT on a phone or tablet](guides/phone-and-tablet.md) · [Settings](guides/settings.md) · [Keys and screen reader](guides/keyboard.md)
- **Work that goes on by itself**: [Gems](guides/gems.md) · [Drives and /goal](guides/goal.md) · [Computer use](guides/computer-use.md) · [Browser](guides/browser.md) · [Work on a server or in a container](guides/work-elsewhere.md)
- **Teams**: [Terrariums](guides/terrariums.md) · [One creature becomes two](guides/become-two.md) · [Connect Claude Code, Codex, agy and others](guides/connect-agents.md) · [Symbionts](guides/symbionts.md) · [External creatures](guides/external-creatures.md)
- **Sessions, cost and upkeep**: [Sessions](guides/sessions.md) · [History search](guides/history-search.md) · [Cost](guides/cost.md) · [Give somebody a copy](guides/give-a-copy.md) · [Back up and move](guides/back-up-and-move.md) · [Updates](guides/app-update.md)
- **Terminal, app and editor**: [The terminal interface](guides/ktui.md) · [Terminal commands](guides/terminal-commands.md) · [KT in scripts](guides/scripts.md) · [The same in the page, ktui and kt](guides/cli-and-ui-equivalents.md) · [Rich CLI](guides/cli-multi-creature.md) · [Desktop app](guides/desktop-app.md) · [VS Code](guides/vscode.md)
- **Other devices and servers**: [Use from outside](guides/use-from-outside.md) · [Several computers](guides/laboratory.md) · [Serving](guides/serving.md) · [Authentication](guides/authentication.md) · [Docker](guides/deployment-docker.md) · [systemd](guides/deployment-systemd.md) · [Reverse proxy](guides/deployment-reverse-proxy.md) · [Package managers](guides/package-managers.md) · [Company and school networks](guides/company-networks.md) · [Downloads that do not arrive](guides/downloads.md)
- **Build by hand**: [Creatures](guides/creatures.md) · [Configuration](guides/configuration.md) · [Custom modules](guides/custom-modules.md) · [Plugins](guides/plugins.md) · [Sub-agents](guides/sub-agents.md) · [MCP](guides/mcp.md) · [MCP server](guides/mcp-server.md) · [Packages](guides/packages.md) · [Chat widgets](guides/chat-widgets.md) · [UI extensions](guides/ui-extensions.md)
- **From Python**: [Programmatic usage](guides/programmatic-usage.md) · [Flows in Python](guides/composition.md) · [Studio from Python](guides/studio.md) · [Session files for programs](guides/session-files.md) · [Drives in Python](guides/programmatic-drive.md) · [Give a Drive back to its creature](guides/drive-identity-recovery.md) · [Examples](guides/examples.md)

## Tutorials

Step by step, from nothing to something that works.

- [Start here](tutorials/start-here.md)
- **A creature**: [From scratch](tutorials/creature-from-scratch.md) · [First creature](tutorials/first-creature.md) · [Where a behaviour belongs](tutorials/thinking-in-modules.md) · [First trigger](tutorials/first-trigger.md)
- **A team**: [First terrarium](tutorials/first-terrarium.md)
- **Extend it**: [First custom tool](tutorials/first-custom-tool.md) · [First plugin](tutorials/first-plugin.md)
- **A package**: [In Studio](tutorials/first-package-in-studio.md) · [By hand](tutorials/first-package.md) · [Share it](tutorials/sharing-a-package.md)
- **More**: [From Python](tutorials/first-python-embedding.md) · [Locking down your host](tutorials/locking-down-your-host.md)

## Concepts

Why things work as they do: [Overview](concepts/README.md) · [Foundations](concepts/foundations/README.md) · [Modules](concepts/modules/README.md) ·
[Several agents](concepts/multi-agent/README.md) · [Python-native](concepts/python-native/README.md) · [Patterns](concepts/patterns.md) ·
[Boundaries](concepts/boundaries.md) · [Implementation notes](concepts/impl-notes/README.md)

## Reference

Every field, flag and signature.

- [`kt` commands](reference/cli.md)
- [Configuration](reference/configuration.md)
- [Built-in tools, sub-agents, inputs and outputs](reference/builtins.md)
- [Built-in plugins](reference/builtin-plugins.md) and [plugin hooks](reference/plugin-hooks.md)
- [Python API](reference/python.md)
- [HTTP API](reference/http.md)

## Map of the source

Each folder has a `README.md` of its own.

```
src/kohakuterrarium/

  One creature
  core/             the agent: events, controller, turns, conversation, tools, jobs, compaction
  bootstrap/        builds the parts of an agent from its config
  modules/          what an extension implements: input, output, tool, trigger, sub-agent, command, plugin, chat app
  builtins/         built-in tools, sub-agents, inputs, outputs, plugins, commands
  builtin_skills/   texts about built-in tools that a model reads on demand
  skills/           skills of the user, the project and packages
  llm/              model services: providers, presets, prices, keys, retries
  parsing/          tool calls in the text of models without native ones
  prompt/           the system prompt, from sections
  commands/         framework commands of creatures with a text format
  mcp/              MCP servers a creature uses

  Screens and places
  browser/          the browser of a creature
  computer/         desktops a creature works at: Linux, Windows, macOS, Android
  screen/           a desktop or browser shown to the user live
  hypha/            a creature here, its tools at another place: SSH, a container, a machine that calls

  Several creatures and machines
  terrarium/        the engine: graphs, channels, wires, recipes, Drives
  laboratory/       the line between a host and its workers
  machines/         what runs at both ends of that line
  session/          saved sessions: store, history, resume, search

  Managing KT
  studio/           catalog, identity, sessions, editors, Gems, symbionts, chat apps
  packages/         install, find and read packages; the marketplace
  package_check/    whether a package, creature or recipe can be used
  looks/            which figure stands for a creature
  stickers/         sticker packs

  Ways in
  api/              the server: HTTP, WebSocket, accounts, other devices
  cli/              the command kt
  terminal/         the interfaces in a terminal
  serving/          the web server and the desktop app as programs
  hosting/          KT on this computer: installs, start at login, tunnels
  launcher/         the start of the packaged app, its releases and updates
  mcp_server/       KT as an MCP server
  external/         agents outside KT that take part in a session
  link/             kt-link, the command those agents use
  compose/          >>, &, |, * for your own code

  Below everything
  utils/            logging, files, processes, paths
  testing/          a scripted model, recorders and builders for tests
  app_icons/        the icon of the app

src/kohakuterrarium-frontend/   the page (Vue)
packaging/desktop/              the desktop app (Tauri)
extensions/vscode/              the VS Code extension
examples/                       creatures, teams, plugins and programs to copy from
docs/                           these texts
site/                           the website
```

The ready-made creatures and teams are a package of their own: [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome).
