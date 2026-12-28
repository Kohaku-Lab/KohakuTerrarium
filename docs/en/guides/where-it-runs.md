---
title: Where KT runs
summary: "On which computers KT runs, where its creatures can work, and from where you reach it: a page, an app, a terminal, VS Code, a phone, a chat app, a script or another agent."
tags:
  - guides
  - install
  - remote
---

# Where KT runs

One KT runs on a computer of yours. Its creatures work there and in other places too: on a server, in a
container, on a second computer, on a screen of their own. You reach the same sessions from every device
and program below, several at the same time.

| You reach it from | KT runs on | Creatures work |
|---|---|---|
| browser, desktop app, terminal, VS Code | Windows, macOS, Linux | in a folder of that computer |
| phone, tablet | a server, in Docker | on a server over SSH, in a container |
| Discord, Telegram, QQ | an Android phone | on other computers with KT, as one team |
| scripts, HTTP, Python | | on a desktop, in Windows or Mac programs, on an Android phone |
| Claude Code, Codex, ChatGPT and other agents | | in a browser |

Every entry goes with every entry of the other columns: KT on your desk, a creature working on a server, and
you answering it from the phone.

## The computer KT runs on

| System | Ways to install |
|---|---|
| Windows, x64 | [one line](terminal-commands.md#install-with-one-line), [desktop app](desktop-app.md) (`.exe`, `.msi`), [winget](package-managers.md#windows), pip |
| macOS 11 or newer, Apple silicon | one line, desktop app (`.dmg`), [Homebrew](package-managers.md#macos), pip |
| Linux, x64 and arm64, glibc 2.28 or newer | one line, desktop app (`.AppImage`, `.deb`, `.rpm`), [apt](package-managers.md#debian-and-ubuntu), [dnf](package-managers.md#fedora), pip |
| Macs with Intel, Alpine Linux | [pip, pipx or uv](terminal-commands.md#with-pip-pipx-or-uv-instead) with Python 3.10 or newer |
| Docker, amd64 and arm64 | [an image with everything, or host and workers apart](deployment-docker.md) |
| Android 8 or newer | [the app](use-from-outside.md#the-android-app): KT on the phone itself, or the page of your computer |

In all of them the sessions, settings and packages lie in one folder, `~/.kohakuterrarium`, which you can
[copy to another computer](back-up-and-move.md). It keeps working without an open window as a
[server in the background](serving.md#kt-serve), which can start at login, or from the
[tray](desktop-app.md#tray-and-attention) of the desktop app.

## Where creatures work

| Place | What is needed there | How |
|---|---|---|
| A folder of the computer KT runs on | nothing | choose it in **New session**, or start `kt` in it |
| A server over SSH | your SSH login; KT and your keys stay here | **Where it works** in New session, `/at`, `kt run --at` ([guide](work-elsewhere.md)) |
| A container on this computer | Docker | the same; KT makes one for you |
| A computer without SSH, or behind a router | one line pasted there | the same, **a computer that calls in** |
| Another computer of yours, also a phone | KT | [Settings → **Machines**](laboratory.md): creatures of one team on several computers |
| Programs with windows | Windows or macOS programs in the background, a Linux desktop, an Android phone, a second Windows seat | Settings → **Computer and browser** ([guide](computer-use.md)) |
| Websites | a browser that KT keeps, with your logins | the same page ([guide](browser.md)) |

A place holds only what the tools of one creature do. A machine holds whole creatures, with models and
logins of its own if you like. [Which one when](work-elsewhere.md#a-place-or-a-machine).

## From where you reach it

| From | How it begins |
|---|---|
| A browser, Chrome or Edge 97, Firefox 104, Safari 16.4 or newer | `kt web`, or `kt serve start`; the page is at `http://127.0.0.1:8001` |
| [The desktop app](desktop-app.md) | open it |
| [A terminal](ktui.md) | `kt`; for a session that runs in a server, [`kt attach`](terminal-commands.md#sessions-that-outlive-the-terminal), also from another computer |
| [VS Code](vscode.md) | the extension **KohakuTerrarium**: the page beside your code |
| [A phone or tablet](use-from-outside.md) | Settings → **Phone and remote**: scan a code, compare a number |
| [Discord, Telegram or QQ](gems.md#in-discord) | connect a bot to a Gems |
| [Your voice](voice.md) | the microphone in every message box |
| [A script or CI](scripts.md) | `kt run --task "…"`, with `--json` and exit codes |
| [Your own program](programmatic-usage.md) | Python, or [HTTP and WebSocket](../reference/http.md) |
| [Claude Code, Codex, agy or another agent](connect-agents.md) | paste the text of `kt link invite` into it |
| [ChatGPT, Claude or another MCP client](use-from-outside.md#let-an-agent-use-this-computer) | Settings → **Phone and remote** → **Agents**, or `kt mcp-serve` |

From another network the way in is a temporary address, a domain of your own, or ngrok; KT sets each of them up
([The ways in](use-from-outside.md#the-ways-in)). Before others can reach your KT, give it
[a login](authentication.md).

## See also

- [Terminal commands](terminal-commands.md): install, update, remove.
- [Several computers](laboratory.md): one team over all of them.
- [Serving](serving.md): start and stop the server.
- [Company networks](company-networks.md) and [Downloads](downloads.md): proxies, mirrors, no access to GitHub.
