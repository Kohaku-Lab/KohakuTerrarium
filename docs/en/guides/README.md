---
title: Guides
summary: "How to do things with KohakuTerrarium: the page and the app, creatures and teams, sessions, the terminal, servers, and building your own."
tags:
  - guides
  - overview
---

# Guides

How to do one thing at a time. Everything there is, on one page: [What is in KT](../whats-in-kt.md).
Step by step from the beginning: [Tutorials](../tutorials/README.md). Why it works as it does: [Concepts](../concepts/README.md). Every field and flag:
[Reference](../reference/README.md).

## First steps

- [Getting started](getting-started.md): install, connect a model, give the first task.
- [Install and set up, every way](setting-up.md): all ways to install, what the setup asks, and what to do when KT does not start.
- [Where KT runs](where-it-runs.md): on which computers, where creatures work, from where you reach it.
- [Models and keys](models-and-keys.md): subscriptions, keys, models on your own computer, and which model by default.
- [Asking before changes](asking-before-changes.md): whether creatures ask before they run a command or change a file.
- [From 2.2 to 3.0](from-2-to-3.md): what an author changes in a package, creature or program written for 2.2.

## The page and the app

- [Find your way around](interface.md): the list at the left, tabs, search with `Ctrl+K`, the first page Lab.
- [A conversation](conversation.md): write, steer while it works, undo a turn, branch, two side by side, commands.
- [Give a creature files](giving-files.md): what the model gets of pictures, documents, sound and video.
- [Voice](voice.md): speak into the message box, and have answers read aloud.
- [Stickers](stickers.md): send them, let a Gems answer with one, make a pack.
- [Channel rooms](channel-rooms.md): talk with a whole team in one room.
- [The graph](graph.md): see a team as a drawing, and rewire it while it works.
- [The workspace](workspace.md): files, the editor, what creatures changed, asking about lines.
- [The terminal in the page](terminal-in-the-page.md): a shell in the folder of a creature, on its machine.
- [What waits for you](proposals.md): approvals, questions, choices and finished work in one list.
- [Canvas and Pearls](canvas.md): the pages, documents, pictures and videos your creatures make.
- [Studio: raise a creature](raising-creatures.md): make a creature by talking, try it, change its parts.
- [Inspector and saved sessions](inspector.md): every turn on a timeline, cost, search, comparison; Status and Debug.
- [KT on a phone or tablet](phone-and-tablet.md): the same KT under a thumb.
- [Settings](settings.md): every section, and what belongs to one device.
- [Keys and screen reader](keyboard.md): all shortcuts of the page.

## Work that goes on by itself

- [Gems](gems.md): creatures that look after your whole KT and wake by themselves.
- [Drives and /goal](goal.md): work a creature keeps at over many turns until its goal is reached.
- [Computer use](computer-use.md): a screen for a creature: Linux, Windows, macOS, Android.
- [Browser](browser.md): a real browser for a creature, with logins you give it.
- [Work on a server or in a container](work-elsewhere.md): a creature here, its commands and files there.

## Teams

- [Terrariums](terrariums.md): several creatures in one team: channels, wires, recipes.
- [One creature becomes two](become-two.md): a second one that knows what the first knows.
- [Connect Claude Code, Codex, agy and others](connect-agents.md): in a team, in a session, or managing KT.
- [Symbionts](symbionts.md): invite an agent from outside KT, with `kt-link`.
- [External creatures](external-creatures.md): run another agent program as a creature.

## Sessions, cost and upkeep

- [Sessions](sessions.md): why a creature stops, resume, projects, compaction, moving a session.
- [History search](history-search.md): find what was said, by words or by meaning.
- [Cost](cost.md): what a session spends, and how to spend less.
- [Give somebody a copy](give-a-copy.md): a session or a Pearl for another account.
- [Back up and move](back-up-and-move.md): copy KT, a new computer, folders that are elsewhere now.
- [Updates](app-update.md): how the app and the one-line install update themselves.

## Terminal, app and editor

- [The terminal interface](ktui.md): pages, keys and commands of ktui.
- [Terminal commands](terminal-commands.md): `kt`, its launcher, sessions that outlive the terminal.
- [KT in scripts](scripts.md): one task from a shell script, CI or cron.
- [The same in the page, ktui and kt](cli-and-ui-equivalents.md): for each thing to do, its place in each of the three.
- [Rich CLI](cli-multi-creature.md): the older inline front end.
- [Desktop app](desktop-app.md): tray, shortcut, windows, the terminal command.
- [VS Code](vscode.md): your creatures beside your code.

## Other devices and servers

- [Use from outside](use-from-outside.md): your KT on your phone, paired with a QR code.
- [Several computers](laboratory.md): several computers as one KT.
- [Serving](serving.md): `kt web`, `kt app`, the `kt serve` daemon.
- [Authentication](authentication.md): host token, admin token, user accounts.
- [Docker](deployment-docker.md): compose recipes with the official images.
- [systemd](deployment-systemd.md): KT as a service of Linux.
- [Reverse proxy](deployment-reverse-proxy.md): nginx and Cloudflare Tunnel in front.
- [Package managers](package-managers.md): apt, dnf, winget, Homebrew.
- [Company and school networks](company-networks.md): proxies, certificates, mirrors.
- [Downloads that do not arrive](downloads.md): choose where files come from.

## Build by hand

- [Creatures](creatures.md): the folder of a creature: config, prompt, tools, inheritance.
- [Configuration](configuration.md): "how do I set X" recipes.
- [Custom modules](custom-modules.md): tools, triggers, inputs, outputs and sub-agents of your own.
- [Plugins](plugins.md): step into a turn: hooks and prompt contributions.
- [Sub-agents](sub-agents.md): specialists inside a creature.
- [MCP](mcp.md): tools of other programs.
- [MCP server](mcp-server.md): KT's tools for other programs.
- [Packages](packages.md): install, make and share them.
- [Chat widgets](chat-widgets.md): interactive UI in answers, and renderers of your own.
- [UI extensions](ui-extensions.md): settings and overlays a package brings.

## From Python

- [Programmatic usage](programmatic-usage.md): `Terrarium`, `Studio`, `Creature` and `Agent` in your own program.
- [Flows in Python](composition.md): one creature after the other, at once, else, again, for every item.
- [Studio from Python](studio.md): catalog, sessions, settings and editors as one class.
- [Session files for programs](session-files.md): what is in a `.kohakutr`, `SessionReader`, history over HTTP.
- [Drives in Python](programmatic-drive.md): create and watch long-lasting work.
- [Give a Drive back to its creature](drive-identity-recovery.md): what Drives keep when a session is stopped.
- [Examples](examples.md): what every folder under `examples/` shows.
