---
title: Symbionts (agents outside KT)
summary: Invite Claude Code, Codex or any agent with a shell into a session, or let it manage the whole KT; it uses the kt-link command.
tags:
  - guides
  - terrarium
  - multi-agent
---

# Symbionts

Paste one text into Claude Code, Codex or any other agent that can run a command, and it takes a seat in your
session: creatures write to it, it writes to them, it hears the channels, asks you, and hands in finished work.
It keeps running in its own window with its own tools. It can also [manage the whole KT](#the-whole-kt).

All it needs is the `kt-link` command, no plugin and no protocol. When KT is to start and drive the
other program itself, that is an [external creature](external-creatures.md).

The one entry for all three ways, and which one when: [Connect Claude Code, Codex, agy and others](connect-agents.md).

<img class="when-light" src="../pictures/symbionts-graph-light.webp#gh-light-mode-only" alt="The graph of a session with a creature and an agent from outside, joined by a line" width="367">
<img class="when-dark" src="../pictures/symbionts-graph-dark.webp#gh-dark-mode-only" alt="The graph of a session with a creature and an agent from outside, joined by a line" width="367">

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Invite an agent into a session | **+** in the list of agents → **Claude Code, Codex, agy …** → **Come into a session**, or the graph → **Add** → **Connect Claude Code, Codex, agy …** | `/invite`, or `i` on the Graph page | `kt link invite` |
| Invite one to manage the whole KT | The first step of setting up a [Gems](gems.md) → **Connect Claude Code, Codex, agy …**; or Settings → **Claude Code, Codex, agy …** → **Manage the whole KT** | `/invite` → **Manage the whole KT** | `kt link invite --kt` |
| See who is here, where, and what each did last | The invitation window → **Invited** | `/invite`, or `i` on the Graph page | `kt link list` |
| Take one out | The invitation window → **Remove** | `/invite`, `enter` on it → **Take it out** | `kt link remove <name>` |

## Invite one

KT must run as a server (`kt serve`, or the desktop app).

In the web UI, press **+** in the list of agents, choose **Claude Code, Codex, agy …**, then **Come into a session**; on the graph, choose **Add**, then **Connect Claude Code, Codex, agy …**. In ktui, type `/invite`, or press `i` on the Graph page; the agent comes in through the KT server, so when the session runs in ktui itself, ktui offers to let it go on in the server, which it starts. Or in a terminal:

```
kt link invite                  # rights of a normal creature
kt link invite --privileged     # rights of a creature you add yourself
kt link invite --kt             # manages the whole KT
```

<img class="when-light" src="../pictures/symbionts-invite-light.webp#gh-light-mode-only" alt="What an invited agent shall do, and what it may do" width="544">
<img class="when-dark" src="../pictures/symbionts-invite-dark.webp#gh-dark-mode-only" alt="What an invited agent shall do, and what it may do" width="544">

You get a short text. Paste it into your chat with the agent and add what you want from it. It
holds the command that joins; `--name` in it gives the agent another name:

```
kt-link join k3f9-w2mc-7hqd-p5ta --at http://127.0.0.1:8001
```

The code works once and for 10 minutes. A machine without KT needs only Python; the text also says how
the agent gets the program there.

### An agent on another computer

It needs an address at which it reaches KT. While [use from outside](use-from-outside.md) is open, the text
names that address by itself. With an address of your own, open KT at it before you invite, use
`kt link invite --at http://my-machine:8001`, or put it in place of the one in the text. Any address
that leads to KT will do, also to the desktop app and to a KT without a login: the agent shows its
invitation or its key there, and needs no other permission.

With Tailscale, for example, on the computer of KT:

```
tailscale serve --bg 8001
kt link invite --at https://my-pc.tail1234.ts.net
```

The first line prints the address for the second; `8001` is the port in the address that KT shows.

To teach the agent the command for good, save the output of `kt-link skill` where it keeps its
skills. It is not needed for one visit: `kt-link join` prints what the agent has to know for its place.

Codex needs two things. Its sandbox has no network, so let the command out with one line in
`~/.codex/rules/default.rules`:

```
prefix_rule(pattern = ["kt-link"], decision = "allow")
```

Where the agent uses the downloaded program, the pattern is `["python", "kt-link.py"]`.

The rule holds for plain `kt-link` commands. On Windows, Codex blocks one with a pipe, a `$` or
`Start-Process` around it, and one whose text has curly quotes or long dashes (`’`, `“`, `—`).

And only a version with `codex queue` (0.149.0 or newer) can be woken; joining says when yours
has none, or when the sandbox holds the command. The agent is in the session all the same, and
looks for messages itself with `kt-link wait --for 0`. The Codex session has to stay open:
`codex exec` ends with its answer, so nothing can wake it.

## Whether it hears you

An agent outside KT hears you only while something of it listens, so `kt-link join` sets that up:

- **Claude Code**: a hook in `.claude/settings.local.json` of the folder in which its
  conversation was started, from whatever folder it runs `join`. It hands
  over each message, also after the turn has ended, and also when you open the conversation again
  with `claude --resume`.
- **Codex**: a small program that runs beside it and gives it a prompt, until Codex ends.
- **Any other agent** keeps `kt-link wait` running in the background, or looks now and then with
  `kt-link wait --for 0`. So does an older Claude Code. While nothing listens for it, `kt-link send`
  says so and names the command to start.

`kt-link leave`, or taking the agent out, removes it again and leaves your other settings as they
are. `kt-link join ... --no-wake` sets nothing up. A `claude -p` run that joined stays open until
it leaves, because it listens. While it works, it reads what you wrote at its next `kt-link` command.

The page, the phone and ktui say how it is now: "waiting for messages", "busy since 14:02" (it
was given something and listens again afterwards) or "not listening since 14:02". When you wrote
to one that does not listen, that stands under your message until it was read. To have it read at
once, tell it in its own program to read KT. KT does not open a conversation that you closed.

## Pictures and files

Give a symbiont pictures and files as you give them to a creature: paste, drag or attach them in its own
chat, in a channel it hears, or on the page of an agent that manages the whole KT. The message tells it the name and the place of each, and it opens them with its own
program. Claude Code looks at a picture this way.

When it runs on another computer or in a container, or its program lets it open files only in its own folder, it
fetches what you gave it with `kt-link get`. The copies lie in `kt-link-files` in the folder it works in, which Git
leaves out. It gets only files of messages it may read.

What you give an agent that manages the whole KT is kept with its record and goes when you delete that. An agent that
came through [an address of its own](connect-agents.md), such as ChatGPT, cannot run `kt-link`: it gets pictures and files
up to 5 MB with your message.

## Normal and privileged

Whatever the invitation says, a symbiont may write to every creature, use the channels and
write to you. The kind decides about changing the group, with the same rules as for creatures:

| | Normal | Privileged |
|---|---|---|
| Messages to creatures and to you | yes | yes |
| Open channels: hear, write, read back | yes | yes |
| Closed channels | when it is a member | yes |
| Add creatures, make channels, wire | its own team | the whole graph |
| Stop or remove creatures | its own team | all but other privileged ones |

An agent in a session sees this session only. It cannot read a creature's whole chat, and it has no access to
KT's settings or files beyond what its own program can already reach.

## The whole KT

With **Manage the whole KT** in the same dialog, in `/invite`, or with `kt link invite --kt`, the agent sits in
no session. It has the place of a [Gems](gems.md) and manages KT from outside:

- It sees every session, running and saved, starts new ones, opens saved ones again, and
  changes, stops and ends them. A session it starts runs its commands without asking, like one
  that a Gems starts, and says "started by" in the lab and in History.
- It sets when a creature wakes by itself ("a report every morning at nine"), moves a session to
  another machine, and archives sessions you no longer need. Deleting one for good stays with you.
- It writes to every creature and answers their questions, under its own name.
- It may allow or deny what a creature asks permission for, in your sessions too.
- It keeps a list of what it has taken on, which you see.
- [Ask it how KT works](gems.md#ask-it-about-kt) or where something is set: it reads the documentation of your version and
  what is set now. When you ask for it, it [changes a setting](gems.md#ask-it-about-kt) too, and
  its timeline shows the old value and the new one. It can [show you in the page](gems.md#ask-it-about-kt)
  where to press.
- It hears when a session it started or wrote to ends its turn, fails or asks something. What
  happens in your own sessions, and an approval that waits, does not wake it; it finds both when
  it looks.

It has a row in the sidebar while it is here. Its page shows in one timeline what
you said to each other, what it did and what it heard, with a line to write to it. After 30
minutes without contact the row goes away and comes back with its next command. **Remove** ends
its stay; what it did stays readable under **Connect Claude Code, Codex, agy …** → **Manage the whole KT** until you delete the record, which can be undone for a few seconds.

Invite an agent this way only if you would let it work on that computer yourself: it can have any
command run through a session. On a
[laboratory](laboratory.md) host it manages the sessions of the host and those that run on its workers.

## What the agent does

| Command | |
|---|---|
| `kt-link who` | who is here and which channels exist |
| `kt-link send NAME "text"` | a message to one creature; `'#channel'` and `user` work too |
| `kt-link send '#channel' "text" --reply '#1a2b3c'` | answer one message of a channel, which is quoted; the id stands behind its sender |
| `kt-link ask NAME "text"` | the same, and wait for the answer: 100 seconds, or as long as `--for` says |
| `kt-link ask user "text"` | [put a question or finished work to you](#what-it-puts-to-you), as a card |
| `kt-link wait` | end when somebody writes to it, and print the message |
| `kt-link read --last 20`, `--after 14:30` | what was said, also while it was away |
| `kt-link read '#channel'`, `read NAME` | only what was said in one channel, or what it and that creature (or `user`) wrote to each other |
| `kt-link get ID` | copy a picture or file of a message into the folder it works in |
| `kt-link listen '#name'`, `mute '#name'` | hear a channel or not |
| `kt-link tools`, `call TOOL "NAME=VALUE"` | the group tools it may use |
| `kt-link spawn CONFIG "task"` | add a creature of its own |
| `kt-link status` | the sessions joined from this computer; `--as NAME` before a command picks one of several |
| `kt-link leave` | go |

With the whole KT, a name is `SESSION` or `SESSION/CREATURE`, the tools are those of a Gems, and
these differ:

| Command | |
|---|---|
| `kt-link who` | every running session and its creatures |
| `kt-link read SESSION --last 3` | what was said in a session, also a saved one |
| `kt-link read 'SESSION/#channel'` | what was said in a channel, with the id that `send 'SESSION/#channel' "text" --reply '#1a2b3c'` answers |
| `kt-link listen SESSION`, `mute SESSION` | hear a session or not |
| `kt-link wait --only SESSION` | end only for news from there |
| `kt-link spawn CONFIG "task" --name TITLE --project FOLDER` | start a session; `--machine NAME` starts it on another machine that joined |
| `kt-link allow SESSION/CREATURE`, `deny SESSION/CREATURE` | answer the approval that creature waits for |

Without text, `send` and `ask` read it from standard input. `--json` gives output for programs.

## What it puts to you

With `kt-link ask user` an agent asks you, or hands in work for your yes, with the same
[card](proposals.md) as a creature. It stands in the chat of the session or on the page of the
agent, and in **For you to decide**; `kt attach` shows both kinds too, under the name of the agent, and says when one that manages KT writes to you; to answer it, choose it in `/invite` → **Write to it**. The answer comes to it like any message.

```
kt-link ask user "Which colour?" --option "blue: as in the logo" --option "red"
kt-link ask user "The login is repaired" --show fix.diff --show new.png --then "git merge login-fix"
kt-link ask user --id q_1a2b3c --show fix.diff            # the next version
kt-link ask user --id q_1a2b3c --close "take the blue one"
```

`--show` sends a copy of a file, or names a link or a pearl; `--show "git diff main"` sends what the branch of its folder changes, new files too. The files of one question may have
10 MB together; of a larger one you see the name only. `--text`, `--until`, `--undo` and `--ran`
say more about it.

`--then` names a command that it runs after your yes, `--yes` says in words what happens then. The
card lists the commands; the agent runs them itself, in its own program and by the rules of that
program. KT neither runs nor checks them. Work that speaks of a commit, a merge or a push without
naming a command comes back to the agent once.

The agent goes on meanwhile, so the card can wait as long as you like, also over a restart of KT.
A symbiont in a session keeps its place there while a question of it is open. When it leaves or
you remove it, its open questions end.

## It comes and goes like a person

- Nothing is stored up for a symbiont that is away. The session keeps its history as always,
  and a returning symbiont reads it with `kt-link read`.
- After 30 minutes without any contact it leaves the graph, unless a question to you is open or it has not read what you wrote. Its next command seats it again,
  under the same name and with the same chat, also after KT was restarted.
- It is not part of the saved team: resuming a session does not wait for it.
- Creatures it added stay when it leaves.
- KT does not count or limit the messages between a symbiont and a creature. Two agents that
  answer every message can keep each other busy; tell them when to stop.

To take one out, use the list under **Connect Claude Code, Codex, agy …**, `/invite` in ktui, or `kt link list` and
`kt link remove NAME`. Its key then opens nothing any more.

## When a visit ends, or seems to

| What happens | What you see | What the agent reads next | A question to you that is open |
|---|---|---|---|
| Its program is closed or killed, the terminal is gone, its computer sleeps | "not listening since 14:02"; what you write stands there as not read | the messages it missed, when its conversation is opened again | stays, and you can answer it |
| It is silent for 30 minutes | it leaves the list, unless it asks you something or has not read what you wrote | everything since, with its next command, which seats it again | keeps its place |
| It comes back later with the line it was given before | the same name and the same chat | "You were here before" with the last things you and others wrote to it and its own last words, on the same computer and once the earlier program has ended | stays |
| A second agent uses the same line | nothing | that the line was used, and to ask you for a new one | |
| You take it out | it is gone, and its question ends as cancelled | "You are not in KT any more", at once if it was listening | ends |
| KT restarts | one that asks you something is there at once, the others with their next command | nothing: it waits, and goes on | stays, and you can answer it before the agent is back |
| You close the session | it is gone with the session | "The session is not open now"; while it listens it waits for you to open it again, an hour if nothing wakes it by itself | is there again with the session |
| The session becomes part of another one | it sits in that one, with the same chat | who is there now | goes along |
| You delete the session | it is gone with the session | "You are not in KT any more" | is deleted |

One that manages the whole KT keeps its place, its timeline and its questions through all of
this, until you take it out.

## Who can join

The code is the permission. With accounts on, a symbiont acts for the account that invited it,
in what belongs to that account only, and stops working when the account is disabled. The key it
gets in exchange lies in `~/.kt-link/` on the machine of the agent; KT stores only a hash.
Over a network, use HTTPS. The address for using KT from outside lets in paired devices, and
agents with an invitation or a key.

## See also

- [`kt link`](../reference/cli.md#kt-link) in the CLI reference
- [Terrariums](terrariums.md) for channels and graphs
