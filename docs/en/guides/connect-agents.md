---
title: Connect Claude Code, Codex, agy and others
summary: The three ways an agent you already use comes into KT (KT starts it, it comes into a session, it manages the whole KT), and which one when.
tags:
  - guides
  - creature
  - multi-agent
---

# Connect Claude Code, Codex, agy and others

The agent you already use can be a member of your team: it talks with your creatures in their channels, hands in
work for your yes, or manages the whole KT from its own window, with its own subscription. One place does it,
**Connect Claude Code, Codex, agy …**, and what the agent is to do decides how it comes in:

| What it is to do | Who starts it | Where it works | In the rest of the docs |
|---|---|---|---|
| **Work in a team** | KT | In KT, like every creature | a creature; agy is an [external creature](external-creatures.md) |
| **Come into a session** | You, in its own window | In its own window; it writes and reads in the session | a [Symbiont](symbionts.md) |
| **Manage the whole KT** | You, in its own window | In its own window; it starts and looks after sessions | a [Symbiont that manages KT](symbionts.md#the-whole-kt) |

## Which one when

- **Work in a team** when it is to do a part of the work with others and be there whenever the
  session is: KT starts it, resumes it with the session, and shows all it does.
- **Come into a session** when you already work with it in its own window and want it to talk with
  your creatures, or yours with it. It keeps its own conversation, settings and tools.
- **Manage the whole KT** when you want to tell one agent what to do and have it start
  sessions, give out work and report to you, as a [Gems](gems.md) does.

## What each program can do

| | Work in a team | Come into a session | Manage the whole KT |
|---|---|---|---|
| Claude Code | Yes: a creature that thinks with Claude Code, through the package `kt-claude-code` | Yes | Yes |
| Codex | Its models: a creature with a model of your ChatGPT subscription. Codex itself comes in by the other two ways | Yes | Yes |
| agy (Google Antigravity) | Yes: agy itself is the creature, through the package `kt-agy` | Yes | Yes |
| Any other agent that can run a command | No | Yes | Yes |

## Where to set it

| Place | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Any time | Settings → **Claude Code, Codex, agy …**; or `Ctrl+K` → **Connect Claude Code** | `/invite`, or `/setup` | `kt link` |
| In a session | **+** in the list of agents → **Claude Code, Codex, agy …** | `/invite` | `kt link add`, `kt link invite` |
| On the graph | **Add** → **Connect Claude Code, Codex, agy …** | `i` on the Graph page | |
| To manage KT | The first step of setting up a [Gems](gems.md) | `/invite` → **Manage the whole KT** | `kt link invite --kt` |
| At the first start | The last row under **With a subscription you have** | `/setup`, in the same place once a model is connected | `kt link` |
| When KT finds one | **Connect** on the Lab page | the line that names it: `/setup` | `kt link` |

## Work in a team

1. Choose the program. The row says whether it is on this computer and signed in, and what to do
   when it is not. With [several machines](laboratory.md), choose first on which one it runs.
2. **Use it** checks the program. While its package is missing the button says **Install … and use
   it**: KT then installs the package, checks the program and sends one short request to a model.
   After your sign-in KT does this by itself. The default model stays when there is one.
3. Choose its model and its name, and add it. Without a session you choose a folder, and a new
   session starts with it.

In a terminal:

```
kt link add                          # asks which one, and for the model
kt link add claude-code --model claude-code/opus
kt link add codex --session harbour
```

`kt link add` needs the KT server (`kt serve`, or the desktop app). While no session is open, it
starts one in the current folder.

Claude Code and agy use their own sign-in on that computer. Codex uses that of KT: **Sign in to
ChatGPT** in the row, or `kt login codex`.

### In the Android app, without a computer

The Android app of KT can have Claude Code and Antigravity without a computer. An iPhone cannot:
iOS lets no app start another program.

1. Open the row and press **Install here**. KT gets the program from its maker, checks it and
   starts it once: about 126 MB to download and 342 MB on the phone for Claude Code, 89 MB and
   288 MB for Antigravity. **Stop** breaks the download off, and it goes on later where it was.
   It goes on while you are in another app, and a notification shows how far it is. When the
   network was away, or Android ended KT, it goes on by itself too.
2. Press **Sign in**. The program itself opens in a terminal and asks for your login. **Open the
   page**, sign in there, copy the code that the page shows, come back and press **Paste the
   code**. Antigravity then asks for your plan: tap the terminal, type the number of the plan
   and press Enter. You sign in to the program, not to KT: the program keeps the login, KT
   stores nothing of it.
3. KT goes on by itself: it installs the package, asks the program and tries a model. If a part of
   it fails, the reason and **Try again** stand there.

The row shows the version and its size, **Update** when the maker has a newer one, and **Remove**,
which leaves the login and the settings of the program. Creatures there also have `bash` and `git`.

It works while the app is not in front and the screen is off, as long as the notification of KT is
there. On its battery the phone may pause the work while it sleeps. Turn off battery saving for KT if
your phone ends it.

## Come into a session, or manage the whole KT

You get a short text and paste it into your chat with the agent. How that goes on, what the agent
may do and what Codex needs in its settings is in [Symbionts](symbionts.md).

## See also

- [Models and keys](models-and-keys.md): the subscriptions and their models for any creature.
- [Creatures](creatures.md): change what a creature is and does.
