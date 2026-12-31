---
title: Asking before changes
summary: Whether creatures ask before they run a command or change a file, how to answer, and how to switch it off for everything at once.
tags:
  - guides
  - approvals
  - permgate
---

# Asking before changes

A creature can ask you before it runs a command or changes something. This page is for switching
that on or off, for the whole KT or one creature, and for choosing which tools need no answer.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Ask, or never ask, in the whole KT | Settings → **Behaviour** → **Ask before changes** | `ctrl+k` → **Ask before changes** | `kt setup --approvals ask` or `free` |
| Answer a question | In the chat | `F2` | |
| Choose what it asks about, how long it waits and where the question appears | Settings → **Behaviour** → **Ask before changes** → **What it asks about, and how** | | |
| Have one creature ask, or let it go ahead | In its chat, beside the model; on a phone in the sheet of the model | `ctrl+k` → **Before … changes something**, `b` on the Graph page, or Settings → **Before changes** | |
| Fix it in a creature's own config | | | [`permgate`](../reference/builtin-plugins.md#permgate) under `plugins:` |

## One creature

Beside the model of a conversation stands **Asks first** or **Goes ahead**. A click shows whose
choice that is, and changes it for this creature:

| Choice | What happens |
|---|---|
| **Ask me first** | It asks from its next call on, also while the whole KT is set to never ask. |
| **Go ahead** | It asks no more, and what waits for your answer goes on. |
| **As in Settings** | Your choice for this creature is gone; it does what Settings says now. |

The others go on as before. The choice stays after a restart, holds for a creature on another
[machine](laboratory.md) too, and creatures it spawns get it when it asks. **Never ask again,
in any conversation** is newer than any choice before it and ends the asking there as well. A copy
that you give to somebody, and a session that you import, begins without it.
`/plugin enable permgate` and `disable` do the same as the first two.

## When a creature asks

On a new install, a session that a person watches asks before a tool runs a command or changes
something: the web page, the desktop app, the VS Code extension, ktui, and `kt run` with `--mode cli`,
`tui` or `ktui`. Reading, searching, notes and messages inside the team need no answer, nor does a command that only lists or reads files, such as `ls -l` or `cat a.md | head`.

`kt run --task`, a creature that uses its configured input and output, and the Python API never ask
because of this: nobody is there to answer. A creature with `permgate` in its config asks wherever
it runs; in the plain lines of a terminal you type the number of the answer, or `y` or `n`.

An install that already has saved sessions, or its own `permgate` default, keeps what it has until
you choose.

## The answers

| Answer | Holds for |
|---|---|
| **Allow once** | This call. |
| **Always allow … in this session** | This tool in this session, for every creature and sub-agent in it, on every machine they run on, after a resume too. What they ask about it already goes on as well. One yes covers every tool that changes files, all browser tools, or all computer tools. Commands are apart from changing files. A copy that you give to somebody or export, and a session that you import, begins without it. |
| **Deny** | This call. The creature is told and goes on. |
| **Never ask again, in any conversation** | The whole KT, see below. With accounts on, an ordinary user reads **Never ask again, in any of my conversations**: it holds for that user's creatures. |

A question of a creature may list calls that run without asking after your yes. Each runs once, also when KT was
started again in between.

After **Never ask again, in any conversation** the chat says that all of KT no longer asks. **Ask as before**
in that line restores what held before the answer: whoever asked asks again, and what you chose for single
creatures is kept. **Settings** beside it opens the switch below. The line stands there until something else
is chosen. In ktui, press ctrl+k and type `ask as before`.

A creature that is spawned by one that asks, asks too. A session that a [Gems](gems.md) or an
[agent outside KT](symbionts.md) starts never asks: nobody sits in front of it.

## Ask or never ask

Settings → **Behaviour** → **Ask before changes** is a switch. The first setup of KT asks the same as a
question, with the answers **Yes, ask me first** and **No, never ask**.

- **On** holds for sessions started from then on. A creature that runs already
  goes on as it began; choose **Ask me first** or **As in Settings** in its chat, or ask your Gems to.
- **Off**, the same as **Never ask again, in any conversation** on a question, holds for every creature at once, running ones and those whose own config lists
  `permgate` too, and lets through what is being asked right now. To be asked again, turn
  it on; to be asked by one creature only, choose that in its chat. Both settings hold for the creatures
  on [other machines](laboratory.md#settings-that-hold-on-every-machine) too, wherever the question came from.

With accounts on, "Never ask again, in any of my conversations" on a question of an ordinary user's creature
applies to that user's creatures only. The answer is stored in `approvals.json` in the config directory.

**Settings → Security check** shows the running creatures that change things without asking, and the tools you
always allow.

## See also

- [`permgate`](../reference/builtin-plugins.md#permgate): every option of the plugin behind it.
- [Locking down your host](../tutorials/locking-down-your-host.md): limits that hold without a question.
