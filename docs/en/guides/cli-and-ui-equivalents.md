---
title: CLI and UI equivalents
summary: Every `kt` subcommand and its frontend surface (or the documented reason it stays CLI-only).
tags:
  - guides
  - cli
  - desktop
  - reference
---

# CLI and UI equivalents

KohakuTerrarium's `kt` CLI and web interface are two faces of the
same engine. This page is the **complete cross-reference** so you can
move between them without guessing.

Legend:

- ✅: Shipped in the UI; no need to leave the desktop app.
- ⚠️: Partial; the UI covers the common path, the CLI is still needed
  for edge cases (listed in *Notes*).
- 🔧: CLI-only by design (deployment / ops). The UI deliberately
  does not expose it.

## Identity / configuration

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt config provider list/add/edit/delete/outage` | Settings → **Providers** | ✅ |
| `kt config llm list/show/add/edit/delete` | Settings → **Models** | ✅ |
| `kt config llm default <name>` | Settings → Models → **Default model** | ✅ |
| `kt model list/show/default` | Settings → **Models** (aliases of `config llm *`) | ✅ |
| `kt config key list/set` | Settings → Providers → inline key field | ✅ |
| `kt config key delete` | Settings → Providers → **···** beside the key → **Delete API key** | ✅ |
| `kt login codex` | Settings → Providers → Codex row → **Log in** | ✅ |
| `kt login <openai/anthropic/...>` | Settings → Providers → inline key field (those providers use API keys, not OAuth) | ✅ |
| `kt config mcp list/add/delete` | Settings → **MCP Servers** | ✅ |
| `kt config mcp edit` | Settings → MCP Servers → row **Edit** button → modal | ✅ |
| `kt config spawn show/set` | Settings → **Behaviour** → How many creatures a creature may add | ✅ |
| `kt config attention show/set` | Settings → **Behaviour** → Messages in a channel | ✅ |
| `kt config node show/set` | Settings → **Behaviour** → **Advanced** → Where creatures run | ✅ |
| `kt config logs show/set` | Settings → **Files** → Log files | ✅ |
| `kt config downloads show/set` | Settings → **Version and updates** → Download sources | ✅ |
| `kt config compaction show/set` | Settings → **Models** → Model for compaction, Compact while idle | ✅ |
| `kt config pictures show/list/set/add/delete` | Settings → **Models** → Model for pictures | ✅ |
| `kt config voice show/list/set/add/words/download/delete` | Settings → Voice, and Models | Says where |
| `kt config moved` | **Library** → **Installed** marks a linked package whose folder is missing | CLI only |
| `kt config show / path` | Settings → **Files** → file table | ✅ |
| `kt config edit <name>` | Settings → Files → **Edit** on a file row | ✅ |
| `kt setup` | Settings → **Providers** → **Connect a model**; the lessons under Settings → **Learn KT** | ✅ |
| `kt config drive` | Settings → Behaviour → **Advanced** → **Drives** | ✅ |

## Sessions

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt resume` (the list) | **History** | ✅ |
| `kt resume <session>` | History → row → **Resume** | ✅ |
| `kt search <session> <query> --mode --agent -k` | Session viewer → **Find** tab | ✅ |
| `kt embedding <session> --provider --model --dimensions` | History → row menu → **Build embeddings** (or Find tab empty-state banner) | ✅ |
| `kt history search/index` | The same as `kt search` and `kt embedding` | ✅ |
| `kt history rebuild` | None: nothing may have the session open | 🔧 |
| `kt drive ...` | **Drives** of an open session; History → **View** → **Drives** for a saved one | ✅ |
| `kt link add/invite/list/remove` | **+** in the list of agents → **Claude Code, Codex, agy …**, see [Connect Claude Code, Codex, agy and others](connect-agents.md) | ✅ |
| `kt gems ...` | The **Gems** row of the sidebar, see [Gems](gems.md) | ✅ |

## Packages

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt list` | **Library** → **Installed** | ✅ |
| `kt info <agent_path>` | Library → Installed → the package | ✅ |
| `kt install <git/local/pypi>` | Library → **Browse**, or **Install from source** for a URL or folder | ✅ |
| `kt uninstall <name>` | Library → Installed → **Uninstall** | ✅ |
| `kt update [target] [--all]` | Library → Installed → **Update**, or **Update all** | ✅ |
| `kt edit @pkg/...` | Library → Installed → **Edit files**, or **Open in Studio** for a linked package | ✅ |
| `kt extension list` | Library → **Modules** | ✅ |
| `kt extension info <name>` | Library → Modules → the module | ✅ |
| `kt mcp list --agent <path>` | Settings → MCP Servers → row **Edit** → the creatures that use it | ✅ |
| `kt marketplace search/info/refresh` | Library → **Browse** | ✅ |
| `kt marketplace list/add/remove/reset` | Library → **Marketplace sources** | ✅ |
| `kt mcp logout <name>` | None | 🔧 |

## Update / self-update

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt self-update` | Settings → **Version and updates** | ✅ |
| `kt self-update --channel/--feed-url/--pin` | Settings → Version and updates → release source | ✅ |
| `kt self-update --check-only / --dry-run` | Settings → Version and updates → **Check for updates** | ⚠️ (no dry-run UI; rare enough to keep CLI-only) |
| `kt self-uninstall` | None: it ends the server that shows the page | 🔧 |

## About / diagnostics

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt --version --verbose` | Settings → **Version and updates** → details | ✅ |
| `kt serve logs --follow --lines` | Settings → Version and updates → **Show the log** | ✅ |
| `kt serve status` | Settings → Version and updates → details | ✅ |
| `kt serve start/stop/restart` | The app **is** the daemon; runs implicitly | ✅ |
| `kt doctor` | Settings → **Security check** shows what is open to others or runs without asking; the test of models and folders is CLI-only | ⚠️ |
| `kt serve at-login` | Settings → **Startup** | ✅ |
| `kt serve tunnel` | Settings → **Phone and remote** | ✅ |
| `kt mcp-serve` | Settings → Phone and remote → **Agents** | ✅ |
| `kt shims` | Settings → Desktop → **Terminal command** | ✅ |

## Lab / multi-node

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt host` / `kt serve start --mode lab-host` | Settings → **Machines** → **Let other machines join** | ✅ |
| `kt client` / `kt lab-client` | Settings → Machines → **Copy command** | ⚠️ (you paste it on the worker host's terminal) |
| Disconnect a worker | Settings → Machines → row menu → **Disconnect** | ✅ |
| Block a worker | Settings → Machines → row menu → **Block** | ✅ |
| Connect a disconnected worker again | Settings → Machines → its row → **Connect again**; or `kt service join` on that computer | ✅ |
| Unblock a worker | Settings → Machines → the row of the blocked worker → **Unblock** | ✅ |
| Make a new pass code | Settings → Machines → More → **Make a new one** | ✅ |

## Deployment / OS service

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt admin users/invitations` | **Admin** → **Accounts**, **Invitations** | ✅ |
| `kt admin set-host-token/set-admin-token` | Admin → **Security** | ✅ |
| `kt admin migrate` | None: KT must not run meanwhile | 🔧 |
| `kt service install/uninstall/status/join/edit` | Settings → **Machines**, the switch of a worker | 🔧 The rest by design: systemd unit installation runs as root on a server. Operators use the CLI or Ansible / Docker. |

## See also

- [Frontend layout](frontend-layout.md): the pages of a session and what opens beside the chat.
- [App update](app-update.md): full update flow internals.
- [Serving guide](serving.md): how the daemon is wired.
- [`kt --help`](../reference/cli.md): terminal-side reference.
