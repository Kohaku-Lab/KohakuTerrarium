---
title: Working on a server or in a container
summary: Let a creature work on another computer over SSH, in a container, or on a machine that connects to KT, while KT and its keys stay where they are.
tags:
  - guides
  - ssh
  - containers
---

# Working on a server or in a container

A creature can work on another computer: its commands, files and web requests are there, while the
creature, its conversation and your keys stay in this KT. Nothing is installed on the other
computer. This page is for looking after a server, for work in a container, and for a machine that
only lends its tools. To have the creature itself run on the server, also while your computer is off,
[add the server as a machine](laboratory.md#add-a-server-you-reach-with-ssh).

<img class="when-light" src="../pictures/works-chat-light.webp#gh-light-mode-only" alt="A conversation with a creature that works on a server, and a terminal of that server beside it" width="720">
<img class="when-dark" src="../pictures/works-chat-dark.webp#gh-dark-mode-only" alt="A conversation with a creature that works on a server, and a terminal of that server beside it" width="720">

## Where to set it

| To do | Web page, desktop app, phone | ktui | Command line |
|---|---|---|---|
| Start a creature that works there | New session → **Where it works** | `/at` before the first message | `kt run <creature> --at dev@vps.example:/srv/bot` |
| Send a creature there, or back | Settings of the creature → **Where it works** | `/at` | |
| Add a server or a container | **Where it works** → **Add a server or container** | `/at`, then the last lines of the list | |
| Fix it in a creature's config | | | [`works_at`](../reference/configuration.md#top-level-fields) |

## From nothing to the first answer

```bash
kt run @kt-biome/creatures/general --at dev@vps.example
```

KT logs in with the `ssh` of this computer, so whatever works in your terminal works here: names from
`~/.ssh/config`, keys, an agent, a jump host, Tailscale, a VPN. KT asks for no password and does not
read your private key; it needs to be one that logs in without a question.

**A server that is new to this computer** shows its fingerprint first. Compare it with the one its owner or
provider gave you and press **It is this server**, once for each server; `kt run` and ktui ask the same. A
script without a terminal stops there: run the `ssh` command it names once. **A server whose key is another one
than before** is not a question of one press: it was set up anew, or somebody stands in between and could read
everything. Ask whoever runs it; KT shows the `ssh-keygen -R` line that forgets the old key.

On the page choose **Add a server or container**, write `dev@vps.example`, press **Test the
connection** and **Use it**. The server is in the list from then on.

<img class="when-light" src="../pictures/works-where-light.webp#gh-light-mode-only" alt="Where it works: this computer, a server, a container, or another computer with KT" width="544">
<img class="when-dark" src="../pictures/works-where-dark.webp#gh-dark-mode-only" alt="Where it works: this computer, a server, a container, or another computer with KT" width="544">

## How to write a place

| Text | What it means |
|---|---|
| `dev@vps.example` | A server over SSH, in the home folder there |
| `dev@vps.example:/srv/bot` | The same, in a folder |
| `dev@vps.example:2222:/srv/bot` | With another port |
| `station:~/app` | A name from your SSH config |
| `container:my-box:/work` | A running container of Docker on this computer |
| `Garden server`, `Garden server:/srv` | A place you saved, by its name |

## The three ways

| Way | For | What you do |
|---|---|---|
| **Server** | Anything you reach by SSH | Write `user@host` or a name of your SSH config |
| **Container** | Work that must not touch this computer | Pick a running one, or press **New container** |
| **Let it connect to KT** | A machine without SSH, or behind a router | Paste one line into a terminal there |

**New container** makes one from the image `python:3.13-trixie` (Python, Git and compilers); another
image can be named. It stays until you delete it, with everything in it.

**Let it connect to KT** needs an address of KT that the machine reaches, see
[Use from outside](use-from-outside.md), or name one of your own under **Another address**.
The line works once, within five minutes. The machine only
does the work it is given: it cannot ask KT for conversations, settings or keys. It stays connected
while that terminal is open, or after it is closed when you choose so; after a restart of the machine
or of KT, and when a temporary address was closed, paste a new line. **Make a new line** above the
conversation gives it, and the creature goes on there by itself. In a home network this connection is
not encrypted.

## What is there, what is here

| | Where |
|---|---|
| Commands, Python, all file tools, `git` | There |
| Pages that `web_fetch` reads | Asked for from there: `localhost` is that computer |
| Files that the creature shows you, and those you give it | Carried over the line |
| Files, changes, undo and terminal beside the chat, `@` files, `!` lines | There |
| The model, the conversation, `memory`, the team, questions to you | Here |
| `web_search`, MCP servers | Here |
| The browser, computer use, MCP servers that the creature starts itself | Not available |

Sub-agents, and creatures that it spawns, work at the same place. [Asking before
changes](asking-before-changes.md) and limits hold as they do here, and a question names the place:
**Run on Garden server**.

### Tools of packages

A tool of a package says itself where it works. One that says nothing is off, because it would act on
the computer KT runs on. **Also use the tools of my packages** turns them all on; they are named there
and run on this computer. On the command line it is `--package-tools`, in a config
`package_tools_here: true`.

## On the server

- **As the user who logs in.** `sudo` works where it asks for no password; for anything else the
  creature gives you the command.
- **What KT leaves there:** one folder, `~/.cache/kohakuterrarium`, with long outputs, and a Python of
  its own if the server has none from 3.10 on. **Remove…** → **Remove it from the server too** deletes it.
- **What the creature leaves running stays.** A program started with `nohup`, `setsid` or `systemd-run`
  runs on after the connection ends. What belongs to a call that still runs ends with **Stop**, and
  when the connection is lost.

The other computer runs Linux or macOS. For Windows, start a KT there and
[connect it as a machine](laboratory.md).

## When the connection is lost

KT connects again by itself: after 1, 2, 5 and 15 seconds, then every minute, for as long as a creature
works there. So a short break of the network, a laptop that slept or a server that restarts need nothing
from you; **Try now** is there for who does not want to wait. A machine that connects to KT calls again by
itself too. Where waiting does not help, as with a key the server does not take, KT stops trying and says
what to do; **Connect again** tries it once you have.

What ran in that moment is over: the creature reads that the line broke and that nobody knows how far it
came, and KT never starts it again by itself. Until the line is back commands and work on files fail:
**nothing ever runs on this computer instead.** A resumed session goes on at the same place.

## A place or a machine

| | A place on this page | [A machine of the laboratory](laboratory.md) |
|---|---|---|
| What is there | Only the tools | The whole creature, in a KT of its own |
| What you install | Nothing | KT |
| When this KT stops | The creature stops too | The creature goes on |

Both go together: a creature that lives on a machine can work on a server; the connection then starts
from that machine, with its SSH login.

## With user accounts

The list is one for this KT: every account that may run commands sees it, and works with the SSH login of
whoever runs KT. A machine that connects to KT belongs to the account that made its line. An account that may
not run commands gets only the places that an administrator opened with **Every account may work here**. When the
administrator closes a place again, conversations that worked there stay, without the tools of that place.

## See also

- [Several machines](laboratory.md)
- [Custom modules: where a tool works](custom-modules.md#where-a-tool-works)
- [`kt run`](../reference/cli.md#kt-run)
