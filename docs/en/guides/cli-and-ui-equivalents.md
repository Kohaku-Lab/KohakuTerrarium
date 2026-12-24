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
| `kt config llm default <name>` | Settings → Models → preset editor → **Set as default** | ✅ |
| `kt model list/show/default` | Settings → **Models** (aliases of `config llm *`) | ✅ |
| `kt config key list/set` | Settings → Providers → inline key field | ✅ |
| `kt config key delete` | Settings → Providers → **···** beside the key → **Delete API key** | ✅ |
| `kt login codex` | Settings → Providers → Codex row → **Log in** | ✅ |
| `kt login <openai/anthropic/...>` | Settings → Providers → inline key field (those providers use API keys, not OAuth) | ✅ |
| `kt config mcp list/add/delete` | Settings → **MCP Servers** | ✅ |
| `kt config mcp edit` | Settings → MCP Servers → row **Edit** button → modal | ✅ |
| `kt config spawn show/set` | Settings → **Creature runtime** → Room for spawned creatures | ✅ |
| `kt config node show/set` | Settings → **Creature runtime** → Where creatures run | ✅ |
| `kt config logs show/set` | Settings → **Software** → Log files | ✅ |
| `kt config show / path` | Settings → **Storage** → file table | ✅ |
| `kt config edit <name>` | Settings → Storage → **Edit** on a file row | ✅ |

## Sessions

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt resume` (the list) | **History** | ✅ |
| `kt resume <session>` | History → row → **Resume** | ✅ |
| `kt search <session> <query> --mode --agent -k` | Session viewer → **Find** tab | ✅ |
| `kt embedding <session> --provider --model --dimensions` | History → row menu → **Build embeddings** (or Find tab empty-state banner) | ✅ |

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

## Update / self-update

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt self-update` | Settings → **Software** | ✅ |
| `kt self-update --channel/--feed-url/--pin` | Settings → Software → release source | ✅ |
| `kt self-update --check-only / --dry-run` | Settings → Software → **Check for updates** | ⚠️ (no dry-run UI; rare enough to keep CLI-only) |

## About / diagnostics

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt --version --verbose` | Settings → **Software** → details | ✅ |
| `kt serve logs --follow --lines` | Settings → Software → **View server log** | ✅ |
| `kt serve status` | Settings → Software → details | ✅ |
| `kt serve start/stop/restart` | The app **is** the daemon; runs implicitly | ✅ |

## Lab / multi-node

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt host` / `kt serve start --mode lab-host` | Settings → **Machines** (visible only in lab-host mode) | ⚠️ (you still launch the host process from the CLI / `kt service`) |
| `kt client` / `kt lab-client` | Settings → Machines → **Spawn client…** writes the exact command | ⚠️ (you paste it on the worker host's terminal) |
| Disconnect a worker | Settings → Machines → row menu → **Disconnect** | ✅ |
| Block a worker | Settings → Machines → row menu → **Block** | ✅ |
| Unblock a worker | Settings → Machines → the row of the blocked worker → **Unblock** | ✅ |
| Rotate pairing token | Settings → Machines → **Rotate pairing token** | ✅ |

## Deployment / OS service

| `kt` verb | UI surface | Status |
|---|---|---|
| `kt service install/uninstall/status/edit` | Settings → **Machines**, the switch of a worker | 🔧 The rest by design: systemd unit installation runs as root on a server. Operators use the CLI or Ansible / Docker. |

## See also

- [Frontend layout](frontend-layout.md): the pages of a session and what opens beside the chat.
- [App update](app-update.md): full update flow internals.
- [Serving guide](serving.md): how the daemon is wired.
- [`kt --help`](../reference/cli.md): terminal-side reference.
