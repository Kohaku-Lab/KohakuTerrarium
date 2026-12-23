---
title: Symbionts (agents outside KT)
summary: Invite Claude Code, Codex or any agent with a shell into a session; it talks with your creatures through kt-link.
tags:
  - guides
  - terrarium
  - multi-agent
---

# Symbionts

A symbiont is an agent that keeps running in its own program (Claude Code, Codex, or anything
that can run a shell command) and visits one of your sessions. In the graph and in the chat it
is a member with its own name: creatures write to it, it writes to them, and you can write to
both. It needs no plugin and no protocol support, only the `kt-link` command.

An [external creature](external-creatures.md) is something else: there KT starts and drives
the other harness. A symbiont was started by you or somebody else and belongs to them.

## Invite one

KT must run as a server (`kt serve`, or the desktop app).

In the web UI, open the graph of the session and choose **Add**, then **Invite an agent**; in the chat, press **+** in the list of agents and choose **Outside agent**. In ktui, type `/invite`, or press `i` on the Graph page; ktui has to be attached to the server (`kt attach`, or `kt ui --daemon <creature>`). Or in a terminal:

```
kt link invite                  # rights of a normal creature
kt link invite --privileged     # rights of a creature you add yourself
```

You get one line to give to the agent, such as:

```
kt-link join k3f9-w2mc-7hqd-p5ta
```

The code works once and for 10 minutes. An agent on another machine needs an address it can
reach: `kt link invite --at http://my-machine:8001`. A machine without KT needs only Python:

```
curl -fsSO http://my-machine:8001/api/link/kt-link.py
python kt-link.py join k3f9-w2mc-7hqd-p5ta --at http://my-machine:8001
```

To teach the agent the command for good, save the output of `kt-link skill` where it keeps its
skills. The first `kt-link join` also tells it how to find this text.

Codex needs two things. Its sandbox has no network, so let the command out with one line in
`~/.codex/rules/default.rules`:

```
prefix_rule(pattern = ["kt-link"], decision = "allow")
```

And only a version with `codex queue` can be woken; `kt-link wait --wake codex` says when yours has none.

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

It sees this session only. It cannot read a creature's whole chat, and it has no access to
KT's settings or files beyond what its own program can already reach.

## What the agent does

| Command | |
|---|---|
| `kt-link who` | who is here and which channels exist |
| `kt-link send NAME "text"` | a message to one creature; `'#channel'` and `user` work too |
| `kt-link ask NAME "text"` | the same, and wait for the answer |
| `kt-link wait` | end when somebody writes to it, and print the message |
| `kt-link read --last 20`, `--after 14:30` | what was said, also while it was away |
| `kt-link listen '#name'`, `mute '#name'` | hear a channel or not |
| `kt-link tools`, `call TOOL JSON` | the group tools it may use |
| `kt-link spawn CONFIG "task"` | add a creature of its own |
| `kt-link leave` | go |

Without text, `send` and `ask` read it from standard input. `--json` gives output for programs.

**How it hears you while it works.** An agent has no open connection, so it keeps one
`kt-link wait` running in the background. The command ends when a message arrives, and tools
such as Claude Code notice that a background command ended. In Codex,
`kt-link wait --wake codex` stays running and queues a prompt instead. Other agents look now
and then with `kt-link wait --for 0`.

## It comes and goes like a person

- Nothing is stored up for a symbiont that is away. The session keeps its history as always,
  and a returning symbiont reads it with `kt-link read`.
- After 30 minutes without any contact it leaves the graph. Its next command seats it again,
  under the same name and with the same chat, also after KT was restarted.
- It is not part of the saved team: resuming a session does not wait for it.
- Creatures it added stay when it leaves.
- KT does not count or limit the messages between a symbiont and a creature. Two agents that
  answer every message can keep each other busy; tell them when to stop.

To take one out, use the list under **Invite an agent**, `/invite` in ktui, or `kt link list` and
`kt link remove NAME`. Its key then opens nothing any more.

## Who can join

The code is the permission. With accounts on, a symbiont acts for the account that invited it,
in that account's sessions only, and stops working when the account is disabled. The key it
gets in exchange lies in `~/.kt-link/` on the machine of the agent; KT stores only a hash.
Over a network, use HTTPS. The address for using KT from outside admits paired devices only,
so an agent cannot join through it.

## See also

- [`kt link`](../reference/cli.md#kt-link) in the CLI reference
- [Terrariums](terrariums.md) for channels and graphs
