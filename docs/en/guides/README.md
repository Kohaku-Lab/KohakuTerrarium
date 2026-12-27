---
title: Guides
summary: Task-oriented how-tos for authoring creatures, composing them, and shipping agents.
tags:
  - guides
  - overview
---

# Guides

Task-oriented docs for people running, building with, and extending KohakuTerrarium.

If you want the mental model, go to [Concepts](../concepts/README.md).
If you want exact fields, flags, or signatures, go to [Reference](../reference/README.md).
If you want a guided first walk-through, go to [Tutorials](../tutorials/README.md).

## Start here

- [Getting Started](getting-started.md): install, authenticate, run your first creature, resume, and open the web UI.
- [Models and keys](models-and-keys.md): connect a provider, store a key or sign in, choose the model.
- [Asking before changes](asking-before-changes.md): whether creatures ask before they run a command or change a file.
- [Working on a server or in a container](work-elsewhere.md): a creature here, its commands and files over SSH, in a container, or on a machine that connects to KT.
- [Settings of the app](settings.md): theme, language, notifications, log files, folders, and what is open to others.
- [Back up and move](back-up-and-move.md): copy KT, a new computer, folders that are somewhere else now.
- [Cost](cost.md): what a session spends, and how to spend less.
- [Terminal commands](terminal-commands.md): install with one line, `kt` and its launcher, sessions that outlive the terminal.
- [KT in scripts](scripts.md): one task from a shell script, CI, cron or PowerShell, its answer and exit code.
- [Terminal interface](ktui.md): the pages, keys and commands of ktui.
- [Raise a creature](raising-creatures.md): say in Studio what a creature shall do, try it, say what was wrong, run it.
- [Creatures](creatures.md): anatomy, inheritance, prompt files, tool/subagent wiring, packaging.
- [Terrariums](terrariums.md): the runtime engine for solo and multi-creature graphs.
- [Studio](studio.md): the management layer for catalog, identity, sessions, persistence, attach, and editors.
- [Sessions](sessions.md): `.kohakutr` files, resume, compaction.

## Build and configure

- [Configuration](configuration.md): task-oriented "how do I configure X" recipes.
- [Plugins](plugins.md): lifecycle hooks and prompt contributions.
- [Sub-agents](sub-agents.md): builtin and inline specialists, runtime budget plugins, and auto-compaction.
- [Connect Claude Code, Codex, agy and others](connect-agents.md): have KT start one in a team, let it come into a session, or let it manage KT; which one when.
- [External creatures](external-creatures.md): run an external agent harness as a creature; interfaces, host services, backend binding.
- [Symbionts](symbionts.md): invite Claude Code, Codex or another agent outside KT into a session, or let it manage the whole KT, with `kt-link`.
- [Custom Modules](custom-modules.md): writing tools, inputs, outputs, triggers, sub-agents.
- [MCP](mcp.md): registering MCP servers per-agent or globally.
- [MCP server](mcp-server.md): expose KT tools and local delegation to external MCP clients.
- [Browser](browser.md): the `browser` plugin: a real Chromium, its six tools, network policy, sandbox and permgate.
- [Computer use](computer-use.md): screens for creatures: one of their own in Docker, in WSL or beside yours on Linux, Windows programs in the background, or an Android phone.
- [Packages](packages.md): `kohaku.yaml` manifests, install modes, publishing.
- [From 2.2 to 3.0](from-2-to-3.md): what an author changes in a package, creature or program written for 2.2.
- [UI extensions](ui-extensions.md): package-owned settings/overlays, owner RPC, shared controls and observed session work.

## Multi-agent and composition

- [Terrariums](terrariums.md): channels, privileged nodes, hot-plug, observers, and the `Terrarium` runtime class.
- [One creature becomes two](become-two.md): a second creature that knows what the first one knows, with a copy of the project of its own.
- [Studio](studio.md): manage running sessions and saved state through the `Studio` class.
- [Composition](composition.md): `>>`, `&`, `|`, `*` pipelines from Python.
- [Programmatic Usage](programmatic-usage.md): embedding `Terrarium`, `Studio`, `Creature`, and lower-level `Agent` objects.
- [Programmatic Drive](programmatic-drive.md): the runtime behind long-lasting work, from Python: create/administer Drives, propose completion, sidecar persistence, resume.
- [Drive identity recovery](drive-identity-recovery.md): what Drives keep when a session is stopped, and stopping it again after a timeout.
- [Drives and /goal](goal.md): a piece of work a creature keeps at over many turns until its goal is reached.
- [Gems](gems.md): creatures that look after your whole KT and wake by themselves.

## Persist and search

- [Sessions](sessions.md): persistence model and resume.
- [History search](history-search.md): embedding providers, FTS and vector search, `search_history` tool.

## Run it somewhere

- [Serving](serving.md): `kt web`, `kt app`, the `kt serve` daemon.
- [Use from outside](use-from-outside.md): your KT on your phone, paired with a QR code.
- [Authentication](authentication.md): host token, admin token, and user accounts.
- [Laboratory](laboratory.md): multi-node deployments: `kt serve start --mode lab-host` + `kt lab-client`, per-worker credentials, multi-node terrariums, cluster resume.
- [Docker deployment](deployment-docker.md): three compose recipes (AIO, host + workers, distributed) using the official GHCR images.
- [systemd deployment](deployment-systemd.md): install as a hardened systemd service via `kt service install`.
- [Reverse-proxy deployment](deployment-reverse-proxy.md): nginx and Cloudflare Tunnel patterns for TLS termination.
- [Desktop app](desktop-app.md): the installed app and `kt app`, the terminal command, how the local server is protected, first-run approval.
- [VS Code](vscode.md): your creatures beside your code, installed and started from the editor.
- [Package managers](package-managers.md): install and update with apt, dnf, winget or Homebrew.
- [Company and school networks](company-networks.md): proxies, certificates of the network, mirrors, a home folder on a share.
- [Downloads that do not arrive](downloads.md): when GitHub or PyPI does not answer or crawls, and how to choose where files come from.
- [App update](app-update.md): how the desktop app and the one-line install update themselves.
- [Frontend layout](frontend-layout.md): the pages of a session in the web dashboard.
- [Two conversations at once](multi-chat.md): a second conversation beside the first.
- [Give a creature files](giving-files.md): what the model gets of pictures, documents and other files.
- [Give somebody a copy](give-a-copy.md): a session or a Pearl for another account of the same server.
- [Splitting tabs](split-tabs.md): several tabs side by side.
- [Slash commands in the web chat](web-chat-slash-commands.md)
- [CLI and UI equivalents](cli-and-ui-equivalents.md): every `kt` command and its place in the web interface.
- [Rich CLI](cli-multi-creature.md): the older inline front end.
- [Canvas](canvas.md): see, compare and keep the pages, documents, code and images your creatures make.
- [Proposals](proposals.md): answer what creatures ask, look at what they hand in and say what to change.
- [Stickers](stickers.md): send them, let a Gems answer with one, and make a pack of your own.
- [Voice](voice.md): speak into the message box, with a model of your own computer if you like, and have answers read aloud.
- [Chat widgets](chat-widgets.md): inline UI, how a creature uses `canvas`, and widget renderers for packages.

## Learn from code

- [Examples](examples.md): what every folder under `examples/` demonstrates.

## See also

- [Concepts](../concepts/README.md): why things work the way they do.
- [Reference](../reference/README.md): exhaustive lookup.
- [Development](../dev/README.md): contributing to the framework itself.
